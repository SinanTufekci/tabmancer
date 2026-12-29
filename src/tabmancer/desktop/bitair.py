"""Bit off the floor: held by the mouse, falling, thrown or in a trick (flown), hopping from floor to floor, flying on its jetpack, and the
moment it is down again. Where it goes is its life's (bitpet.Life); here is how it holds itself on the way, as bitacts
has it for the moves on a floor. Every pose goes smoothly into the next: nothing here is in steps."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING

from ..bitart import PINK, RED, Arm, Effect, Frame
from .bitacts import PIXELS, TAU, breath, during, dust, ease, eyes, hang, mix, reach, up
from .bitfine import EYES, LIT, SPIRIT, Fine, Mark
from .bitlooks import holding, raising

if TYPE_CHECKING:
    from .bitpet import Life

FPS = 30


def within(value: float, most: float) -> float:
    return max(-most, min(most, value))


def base(b: Life, **more) -> Fine:
    """What every pose in the air begins with: its lamps bright, red while a session waits for you."""
    red = {"beacon_colour": RED} if b.waiting else {}
    return replace(Fine(beacon=1.0, chest=0.95, blush=False), **red, **more)


def trailing(lean: float, out: float) -> tuple[Arm, Arm]:
    """Its arms swept back by the wind of its own flight."""
    return hang(max(2.0, out + lean)), hang(max(2.0, out - lean))


def loves(b: Life) -> dict:
    """Its eyes as it is petted in the air: hearts for a while, then blissful."""
    return {"eyes": "heart"} if 18 < b.hover_heart <= 40 else {"lids": eyes("happy")}


def hearts(t: float, left: float) -> list[Effect]:
    """Hearts going up from its head, one after the other."""
    found: list[Effect] = []
    for i in range(3):
        a = (t * 0.9 + i / 3) % 1
        side = 1 if i % 2 else -1
        found.append(Mark("heart", 51 + side * (22 + 8 * a) + 2 * math.sin(a * 8), 16 - 24 * a, size=0.55 + 0.45 * a,
                          alpha=min(1.0, 6 * a) * (1 - a) ** 0.6 * min(1.0, left * 4), turn=side * 10 * math.sin(a * 7)))
    return found


# --- in your hand -------------------------------------------------------------------------------------

def held(b: Life) -> Frame:
    """Held at its head: the rest of it hangs and swings after, its legs last. Left hanging still it looks up at you and
    paddles; moved fast it holds on; shaken it sees stars."""
    t, swing, pull = b.beat / FPS, b.drag_swing, b.drag_lift
    shaken = b.drag_shake >= 2.0
    fast = ease((max(abs(swing), abs(pull)) - 2.0) / 3.0)
    paddle, sway = math.sin(t * TAU * mix(0.9, 2.6, fast)), math.sin(t * 2.1)
    kick = mix(1.3, 3.2, fast)
    pose = base(b, lift=4.5, squash=max(0.96, min(1.11, 1.05 - pull * 0.007)), lean=within(swing * 0.8 + 1.4 * sway, 18),
                tilt=within(swing * 0.5 - 1.6 * sway, 14), turn=within(swing * 0.8, 18) + 4 * sway,
                hip=(within(-swing * 0.10, 2.5), 0.0), steps=(within(-swing * 0.35, 6) + paddle * kick * 0.5,
                                                             within(-swing * 0.35, 6) - paddle * kick * 0.5),
                left_foot=max(0.0, kick + paddle * kick * 0.8), right_foot=max(0.0, kick - paddle * kick * 0.8),
                pitch=(12.0 + 10 * paddle, -12.0 + 10 * paddle), look=(within(-swing * 0.2, 3.0), mix(-2.2, 0.8, fast)),
                left=up(mix(2, -12, fast) + 10 * fast * paddle) if fast > 0.3 else hang(30 + 7 * paddle),
                right=up(mix(2, -12, fast) - 10 * fast * paddle) if fast > 0.3 else hang(30 - 7 * paddle),
                antenna=within(swing * 1.25 - pull * 0.6 + b.antenna, 28.0), blush=shaken)
    if shaken:
        stars = [Mark("star", 51 + 27 * math.cos(a), 8 + 5.5 * math.sin(a), size=0.75 + 0.2 * math.sin(a),
                      alpha=0.62 + 0.38 * math.sin(a), turn=math.degrees(a)) for a in (t * 7 + k * TAU / 3 for k in range(3))]
        return Frame(replace(pose, eyes="dizzy"), stars)
    calm_now = fast < 0.2 and t > 1.0
    return Frame(replace(pose, lids=eyes("wide" if fast > 0.5 or t < 0.35 else "happy" if calm_now and t % 3.4 < 1.5 else "open")))


# --- falling, and thrown or in its tricks ---------------------------------------------------------------------------

def fall(b: Life) -> Frame:
    """Startled first; then the fall takes it, legs running on nothing; at the last its feet look for the floor (and
    its jetpack catches it, from high up)."""
    t = b.beat / FPS
    fast = min(1.0, b.fall_speed / 4.0)
    run, flap = math.sin(t * TAU * 2.6), math.sin(t * TAU * 3.1)
    lean = within(b.air_lean, 14)
    if b.fall_flare:
        left, right = hang(56 + 5 * flap), hang(56 - 5 * flap)
        return Frame(base(b, lift=4.0, squash=1.06, lean=lean * 0.6, tilt=-lean * 0.25, turn=lean * 0.7, steps=(-1.5, 1.5),
                          left_foot=0.6, right_foot=1.2, pitch=(-8.0, 8.0), left=left, right=right, lids=eyes("wide"),
                          look=(within(b.vel_x * 0.6, 2.0), 3.0), antenna=within(-18.0 - b.vel_x * 3.0, 28)),
                     [Effect("spark", 55 + side * (13 + 6 * a), 72 + 6 * a, size=0.8 * (1 - 0.4 * a), alpha=0.9 * (1 - a))
                      for side in (-1, 1) for a in ((t * 3.4 + (side + 1) / 4) % 1,)])
    much = ease((fast - 0.15) / 0.5)
    return Frame(base(b, lift=4.2, squash=1.03 + 0.09 * fast, lean=lean + 1.5 * flap * much, tilt=-lean * 0.25 + 3.0 * flap,
                      turn=within(lean * 0.8 + 9 * run, 20), steps=(3.4 * run * much, -3.4 * run * much),
                      left_foot=2.6 + 2.2 * run, right_foot=2.6 - 2.2 * run, pitch=(10.0 * run, -10.0 * run),
                      left=up(-14 + mix(5, 15, much) * flap), right=up(-14 - mix(5, 15, much) * flap),
                      eyes="surprised" if fast > 0.65 or t < 0.3 else "open", lids=None if fast > 0.65 or t < 0.3 else eyes("wide"),
                      look=(within(b.vel_x * 0.6, 2.5), 3.0), antenna=within(-16.0 - 7 * flap - b.vel_x * 4.0, 28)))


def flown(b: Life) -> Frame:
    """In a flight of bitflight's, thrown or in a trick: startled as it is let go, then glad of it. Which way up it is, the
    flight says; here is the rest of it."""
    n, t = b.now, b.air
    wave_ = math.sin(t * TAU * 2.9)
    if n is None:
        return Frame(base(b, lift=6.0, left=up(-14), right=up(-14), eyes="surprised"))
    d, act, flutter = 1 if n.speed[0] >= 0 else -1, n.act, math.sin(t * TAU * 4)
    if act == "startled":
        return Frame(base(b, lift=6.0, left=up(-14 + 15 * wave_), right=up(-14 - 15 * wave_), eyes="surprised", left_foot=3 + 2 * wave_,
                          right_foot=3 - 2 * wave_, antenna=-20.0 * d))
    if act == "crouch":
        k = math.sin(math.pi * n.done)
        return Frame(base(b, squash=1 - 0.13 * k, knees=0.7 * k, left=hang(30), right=hang(30), lids=eyes("focused"), look=(0.0, -2.5)),
                     dust(n.done * 0.9, 1.15))
    if act in ("glide", "boost", "slow"):
        return Frame(base(b, lift=6.0, squash=1.05, turn=14.0 * d, body=8.0 * d, left=hang(16 + 3 * flutter), right=hang(16 - 3 * flutter),
                          steps=(1.2 * flutter, -1.2 * flutter), lids=eyes("happy"), look=(0.0, -3.0), head_y=-0.6, antenna=10 * flutter))
    if act == "loop":
        return Frame(base(b, lift=6.0, squash=1.02, turn=12.0 * d, left=hang(58), right=hang(58), knees=0.6, eyes="star", look=(0.0, -2.0)))
    if act == "turn":
        return Frame(base(b, lift=5.0, squash=1.02, turn=-12.0 * d, knees=0.75, left=hang(44), right=hang(44), lids=eyes("focused"), look=(0.0, 2.6)))
    if act == "brake":
        return Frame(base(b, lift=5.0, squash=1.05, turn=-14.0 * d, knees=0.1, left_foot=1.0, right_foot=2.0, left=hang(56 + 4 * wave_),
                          right=hang(56 - 4 * wave_), lids=eyes("squint" if n.done < 0.6 else "happy"), look=(0.0, 3.0), antenna=16 * wave_))
    if act in ("climb", "eight", "pull"):
        return Frame(base(b, lift=6.0, squash=1.03, turn=16.0 * d, body=9.0 * d, left=hang(26 + 3 * flutter), right=hang(26 - 3 * flutter),
                          steps=(1.3 * flutter, -1.3 * flutter), left_foot=2.0, right_foot=1.5, lids=eyes("focused" if act == "climb" else "happy"),
                          look=(2.0 * d, -1.0)))
    if act == "barrel":
        spin = 360 * sum(ease((n.done - at + 0.13) / 0.26) for at in (0.25, 0.75))
        starry = 0.12 < n.done < 0.38 or 0.62 < n.done < 0.88
        return Frame(base(b, lift=6.0, turn=spin, body=spin, left=hang(56), right=hang(56), eyes="star" if starry else "open",
                          lids=None if starry else eyes("happy")))
    if act == "cork":
        spin = 360 * n.turns * n.done
        return Frame(base(b, lift=6.0, turn=spin, body=spin, left=hang(12), right=hang(12), lids=eyes("happy"), look=(0.0, -2.0)))
    if act == "peek":
        return Frame(base(b, lift=6.0, left=up(0), right=up(0), lids=eyes("wide"), look=(1.5 * d, 3.0)))
    if act == "dive":
        return Frame(base(b, lift=6.0, squash=1.06, left=hang(8), right=hang(8), lids=eyes("focused"), look=(0.0, -3.0), antenna=10 * flutter))
    if act == "cut":
        late, float_ = n.done > 0.72, math.sin(t * 5)
        return Frame(base(b, lift=6.0, left=up(-4 + 8 * float_), right=up(-4 - 8 * float_), left_foot=3 + math.sin(t * 4), right_foot=3 - math.sin(t * 4),
                          lids=eyes("wide" if late else "happy"), look=(0.0, 2.0 if late else -2.0), antenna=14 * math.sin(t * 3)))
    if act == "relight":
        return Frame(base(b, lift=5.0, squash=1.05, left=hang(54), right=hang(54), lids=eyes("squint"), look=(0.0, 3.0)))
    k, ride = n.done, math.sin(t * 4.2)  # down
    out = 30 + 7 * ride + 16 * ease((k - 0.7) / 0.2)
    return Frame(base(b, lift=mix(8.0, 1.0, ease((k - 0.7) / 0.3)), squash=1.02, turn=10 * (1 - k), left=hang(out), right=hang(out),
                      left_foot=2.5 * (1 - k), right_foot=1.8 * (1 - k), steps=(1.5 * ride * (1 - k), -1.5 * ride * (1 - k)), lids=eyes("happy"),
                      look=(0.0, 2.2 if k > 0.35 else 0.0), antenna=-8 * ride))


def rite(b: Life) -> Frame:
    """Bringing sessions back: it flies there with its staff, raises it, and strikes; then it stands on its light and waits."""
    n, t = b.now, b.air
    if n is None or n.act not in ("climb", "raise", "stand"):
        made = flown(b)
        return replace(made, pose=holding(made.pose))
    d, wave_ = b.direction, math.sin(t * TAU * 1.1)
    if n.act == "climb":
        flutter = math.sin(t * TAU * 4)
        return Frame(holding(base(b, lift=6.0, squash=1.03, turn=20.0 * d, body=11.0 * d, left=hang(26 + 3 * flutter), right=hang(26),
                                  steps=(1.3 * flutter, -1.3 * flutter), left_foot=2.0, right_foot=1.5, lids=eyes("focused"), look=(2.0 * d, -1.0))))
    since = n.since if n.act == "stand" else 0.0
    up_, down = (ease(n.done / 0.6), 0.0) if n.act == "raise" else (1.0, ease(since / 0.07))
    high, hit = up_ * (1 - down), down * (1 - ease((since - 0.4) / 0.3))
    pose = raising(high, t)
    arm = replace(pose.right, to=(pose.right.to[0] - 2 * hit, pose.right.to[1] + 5 * hit))
    red = {"beacon_colour": RED} if b.waiting else {}
    return Frame(replace(pose, right=arm, left=hang(mix(26, 48, up_) * (1 - down) + (13 + 2 * wave_) * down), lift=mix(6.0, 3.0, down),
                         squash=1 + 0.05 * high - 0.11 * math.sin(math.pi * min(1.0, since / 0.24)), turn=12.0 * d, body=8.0 * d,
                         knees=0.35 * (1 - down), left_foot=2 * (1 - down), right_foot=1.6 * (1 - down),
                         lids=eyes("focused" if since < 1.2 else "open"), look=(2.4 * d * down, -2.4 * high + 0.6 * down), antenna=6 * wave_, **red))


def landed(b: Life, frames: int) -> tuple[dict, list[Effect]]:
    """Down: it sinks into its knees as deep as it came from high, its arms go out to hold it, it comes up a little too
    far, and dust goes off to both sides."""
    step = frames - b.land_bounce
    k, hard = step / max(1, frames - 1), b.land_impact
    deep = min(0.17, 0.13 * hard)
    squash = mix(1.0 - deep, 1.0 + 0.03 * hard, ease(k / 0.6)) if k < 0.6 else mix(1.0 + 0.03 * hard, 1.0, ease((k - 0.6) / 0.4))
    out = 1 - ease(k / 0.9)
    return ({"squash": squash, "head_y": 2.4 * hard * max(0.0, 1.0 - k * 2.0), "left": hang(10 + 34 * out * min(1.0, hard)),
             "right": hang(10 + 34 * out * min(1.0, hard)), "look": (0.0, 1.6 * out)}, dust(k * 0.95, min(1.4, 0.95 * hard)))


def splash(u: float, x: float, y: float, size: float = 1.0) -> list[Effect]:
    """Squares of its spirits' light knocked out of a floor, there (u: 0 to 1 through it), up and to both sides and down again."""
    found: list[Effect] = []
    for i in range(10) if 0 < u < 1 else ():
        side, far, high = 1 if i % 2 else -1, 7 + (i * 5) % 9 * 2.6, 9 + (i * 7) % 5 * 4.0
        found.append(Effect("pixel", x + side * far * size * (1.0 if side > 0 else 0.6) * (1 - (1 - u) ** 2), y - 1 - high * size * 4 * u * (1 - u), size=(1.05 if i % 3 else 1.35) * (1 - u) ** 0.7,
                            colour=LIT if i % 3 == 0 else SPIRIT))
    return found


def knelt(b: Life) -> tuple[dict, list[Effect]]:
    """Down from high: onto one knee and its staff's foot, squares knocked out of the floor; its cape comes down after it, it
    looks up, its eyes light, and it stands. From less high (land_cool), half as deep and half as long."""
    long = b.land_for / FPS
    s, cool, d = long - b.land_bounce / FPS, b.land_cool, b.direction
    k = s / long
    down = 1 - ease((k - 0.62) / 0.36)  # how far it is on its knee
    deep = down * mix(0.5, 1.0, cool)
    looks = ease((k - 0.36) / 0.16)  # its head comes up
    lit = during(k, 0.44, 0.86, 0.10)
    eyes_ = eyes("closed") if k < 0.34 and "closed" in EYES else eyes("focused")
    red = {"beacon_colour": RED} if b.waiting else {}
    pose = {"hip": (0.0, 7.0 * deep), "squash": 1 - 0.13 * max(0.0, 1 - s / 0.13) * mix(0.7, 1.0, cool) - 0.05 * deep, "lean": 9.0 * d * deep,
            "tilt": 7.0 * d * deep * (1 - looks), "head_y": 5.0 * deep * (1 - looks) - 1.0 * lit, "turn": 16.0 * d * deep, "body": 12.0 * d * deep,
            "steps": (-9.0 * deep if d < 0 else -7.0 * deep, 9.0 * deep if d > 0 else 7.0 * deep), "left_foot": 0.0, "right_foot": 0.0,
            "pitch": (52.0 * deep, 0.0) if d > 0 else (0.0, -52.0 * deep), "left": hang(mix(12, 66, deep)), "staff": 1.0,
            "right": hang(9), "lids": eyes_ if k < 0.4 else eyes("focused") if k < 0.72 else eyes("happy"), "look": (1.5 * d * looks, mix(3.0, -1.6, looks) * down),
            "flare": 1 + 0.9 * lit * cool, "beacon": 0.6 + 0.4 * lit, "chest": 0.6 + 0.4 * lit, **red}
    foot = 55 + 45 + 3 * d
    return pose, [*splash(s / 0.42, foot, 75.5, mix(0.75, 1.15, cool)), *dust(min(1.0, s / 0.3) * 0.95, mix(0.9, 1.4, cool))]


# --- from floor to floor ----------------------------------------------------------------------------------

def hop(b: Life) -> Frame:
    """A jump across, with no jetpack: off from its knees, legs drawn up at the top, feet ahead for the landing."""
    u, d = min(1.0, b.beat / max(1, b.hop_for)), b.direction
    top = math.sin(math.pi * u)
    down = ease((u - 0.55) / 0.45)
    push = 1 - ease(u / 0.25)
    arms = {"left": hang(20 + 40 * (1 - push)), "right": hang(20 + 40 * (1 - push))} if u < 0.18 else {
        "left": up(6 - 16 * top), "right": up(6 - 16 * top)} if u < 0.72 else {"left": hang(58), "right": hang(58)}
    pose = base(b, squash=1.06 - 0.12 * max(0.0, 1 - b.beat / 2) - 0.03 * top, lift=0.0, knees=0.9 * top ** 0.8,
                turn=d * (20 - 8 * down), body=d * 14.0, lean=d * mix(9, -5, down), tilt=d * mix(-3, 2.5, down),
                steps=(d * 3.0 * down - d * 2 * push, d * 1.4 * down - d * 4 * push), pitch=(-9.0 * d * down, -9.0 * d * down),
                lids=eyes("focused" if u < 0.12 else "happy" if u < 0.7 else "wide"), look=(d * 2.4, mix(-1.8, 2.4, down)),
                antenna=-d * mix(12, -8, down), beacon=0.8, chest=0.75, **arms)
    return Frame(pose)


# --- on its jetpack -----------------------------------------------------------------------------------------

def crouch(b: Life, k: float) -> Frame:
    """Before it lifts off: down into its knees, eyes on where it is going, dust blown off to its sides."""
    d = b.direction
    low = ease(k / 0.55) * (1 - 0.55 * ease((k - 0.75) / 0.25))
    return Frame(base(b, lift=1.0 * ease((k - 0.7) / 0.3), squash=1 - 0.14 * low, head_y=1.8 * low, turn=d * 13.0, body=d * 7.0,
                      lean=d * 4.0 * low, left=hang(12 + 20 * low), right=hang(12 + 20 * low), lids=eyes("focused"),
                      look=(d * 2.0, -2.0), antenna=-d * 8.0), dust(k * 0.9, 1.15))


def cruise(b: Life, lean: float, t: float, *, high: float = 9.6, spin: float = 0.0) -> Fine:
    """Under way: it lies into the wind, head up to see where it goes, arms swept back, its legs behind it."""
    bob, flutter = math.sin(t * TAU * 0.9), math.sin(t * TAU * 2.4)
    much = min(1.0, abs(lean) / 16)
    left, right = trailing(lean * 1.15, mix(26, 34, much) + 1.6 * flutter)
    trail = -lean * 0.42
    return base(b, lift=high + 1.1 * bob, squash=1.02 + 0.03 * much, turn=within(lean * 1.45, 30) + spin, body=within(lean * 0.9, 20) + spin,
                lean=lean, tilt=-lean * 0.38, head_y=-0.5 * much, hip=(-lean * 0.05, 0.0),
                steps=(trail + 1.3 * flutter * much, trail * 0.75 - 1.3 * flutter * much), left_foot=2.2 + 0.8 * bob + 1.4 * much,
                right_foot=1.8 - 0.6 * bob + 0.7 * much, pitch=(lean * 1.1, lean * 0.9), left=left, right=right,
                look=(within(lean * 0.2, 3.0), -0.6), antenna=within(-lean * 1.1 - 2 * flutter * much, 28))


def brake(b: Life, k: float) -> Fine:
    """Coming down: back against its flames, feet ahead and reaching for the floor, arms out."""
    d, wave_ = b.direction, math.sin(b.beat * 0.9)
    return base(b, lift=mix(6.5, 1.2, ease(k)), squash=1.03, turn=d * mix(16, 6, k), body=d * mix(10, 4, k), lean=-d * mix(10, 2, ease(k)),
                tilt=d * mix(5, 1, k), hip=(d * 1.2 * (1 - k), 0.0), steps=(d * mix(3.4, 0.4, k), d * mix(1.6, 0.0, k)),
                left_foot=1.5 * (1 - k), right_foot=0.7 * (1 - k), pitch=(-d * 12.0 * (1 - k), -d * 12.0 * (1 - k)),
                left=hang(46 + 3 * wave_), right=hang(46 - 3 * wave_), lids=eyes("wide" if k < 0.7 else "squint"),
                look=(d * 1.4, 2.8), antenna=d * 13.0 * (1 - 0.5 * k))


def round_(b: Life, frames: float) -> float:
    """How far round it is in a turn on its own axis (0 when it is in none)."""
    return b.direction * 360.0 * ease(1.0 - b.hover_spin / frames) if b.hover_spin > 0 else 0.0


def glitter(b: Life, t: float) -> list[Effect]:
    """Sparks it leaves, turning or doing its figure eight."""
    d = b.direction
    found: list[Effect] = []
    for i in range(3):
        a = (t * 1.5 + i / 3) % 1
        found.append(Effect("spark", 51 - d * (24 + 12 * a) + 5 * math.sin(i * 2.4 + int(t * 1.5 + i / 3) * 1.7), 22 + 16 * i + 6 * a,
                            size=1.0 - 0.6 * a, alpha=0.9 * (1 - a)))
    return found


COME = 26  # frames the week's present takes to come together in its hands


def with_present(pose: Fine) -> Fine:
    return replace(pose, prop="present", prop_at=(55.0, 63.0), left=reach(43, 64), right=reach(67, 64), look=(pose.look[0], 1.6))


def coming(b: Life, k: float, made: Frame) -> Frame:
    """The end of its figure eight: squares fly in from all round, and are a present in its hands."""
    pose = with_present(made.pose)
    if k < 0.8:
        pose = replace(pose, prop=None)
    middle, found = 63.0 - pose.lift, []
    for i in range(12):
        u = k * 1.35 - 0.03 * i
        if 0 < u < 1:
            far, a = 62 * (1 - u * u), i * 2.4 + 1.4 * u
            found.append(Effect("pixel", 55 + far * math.cos(a), middle + far * 0.75 * math.sin(a), alpha=min(1.0, 3 * u), colour=PIXELS[i % len(PIXELS)]))
    return Frame(replace(pose, eyes="open", lids=eyes("happy"), blush=True), found)


def hover(b: Life) -> Frame:
    asc, hold, desc = b.hover_phase
    t = b.beat / FPS
    if b.beat <= asc and not b.hover_from_air and b.beat <= 6:
        return crouch(b, b.beat / 6)
    if b.beat <= asc:
        pose = cruise(b, within(b.air_lean, 20), t)
        if b.hover_heart > 0:
            return Frame(replace(pose, blush=True, beacon_colour=PINK, **loves(b)), hearts(t, b.hover_heart / FPS))
        near = ease((b.beat / max(1, asc) - 0.8) / 0.2)
        mood = "worried" if b.visiting == "worried" else "focused" if b.beat < asc * 0.3 or b.visiting not in ("", "cheer") else "happy"
        return Frame(replace(pose, lids=eyes(mood), look=(pose.look[0], mix(-2.0, 0.0, near))))
    if b.beat <= asc + hold:
        if b.gift and asc + hold - b.beat < COME:
            return coming(b, 1 - (asc + hold - b.beat) / COME, floating(b, b.beat - asc, t))
        return guest(b, (b.beat - asc) / FPS, (asc + hold - b.beat) / FPS) if b.visiting else floating(b, b.beat - asc, t)
    k = min(1.0, (b.beat - asc - hold) / max(1, desc))
    if b.gift:
        way_down = brake(b, (k - 0.72) / 0.28) if k >= 0.72 else cruise(b, within(b.air_lean, 12), t, high=9.6 - 2.5 * k)
        return Frame(replace(with_present(way_down), lids=eyes("happy"), blush=True))
    if k >= 0.72:
        return Frame(brake(b, (k - 0.72) / 0.28))
    spin = round_(b, 14.0)
    pose = replace(cruise(b, within(b.air_lean, 22), t, high=9.6 - 2.5 * k, spin=spin), lids=eyes("happy"))
    return Frame(replace(pose, look=(pose.look[0], 1.8)), glitter(b, t) if spin else [])


def floating(b: Life, gone: int, t: float) -> Frame:
    """In one place in the air, or doing its tricks there: it rides on its flames as on water, its legs a little after its
    body, and looks about; at you, if your mouse is near."""
    s = gone / FPS
    moving = bool(b.hover_trick) or (b.hover_follow and math.hypot(b.vel_x, b.vel_y) > 0.85)
    loving = b.hover_heart > 0
    spin = round_(b, 18.0)
    if moving:
        eight = s % 3.8
        pose = cruise(b, within(b.air_lean, 22), t, spin=spin)
        starry = bool(b.hover_trick) and 1.5 < eight < 2.2
        pose = replace(pose, eyes="star" if starry or spin else "open", lids=None if starry or spin else eyes("happy"), blush=bool(b.hover_trick))
        return Frame(pose, glitter(b, t) if b.hover_trick or spin else hearts(t, b.hover_heart / FPS) if loving else [])
    seen = abs(b.gaze[0]) > 0.05 or abs(b.gaze[1]) > 0.05
    if seen:
        gx, gy = within(b.gaze[0], 1.0), within(b.gaze[1], 1.0)
    else:  # it looks about by itself
        gx, gy = 0.85 * math.sin(s * 1.35), 0.25 + 0.18 * math.sin(s * 1.95)
    drift = within(b.air_lean, 12)
    ride, after = math.sin(s * 4.2) + 0.45 * math.sin(s * 2.1), math.sin(s * 4.2 - 0.9)
    alone = not seen and not loving
    turn_ = s % 3.7
    peek = during(turn_, 0.7, 1.6, 0.22) * (1 if gx >= 0 else -1) if alone else 0.0
    waving = alone and 1.95 < turn_ < 2.75
    blinks = alone and not waving and s % 2.6 > 2.5
    paddle = math.sin(s * 2.6)
    if loving:
        mood = loves(b)
    elif waving or b.hover_follow:
        mood = {"lids": eyes("happy")}
    elif blinks:
        mood = {"lids": eyes("blink")}
    elif b.eyes not in ("normal", "blink", "open"):
        mood = {"eyes": b.eyes}
    else:
        mood = {"lids": eyes("open")}
    if spin:
        mood = {"eyes": "star"}
    pose = base(b, lift=9.6 + 1.3 * ride, squash=1.02 + 0.014 * after, head_y=-0.6 * after, turn=gx * 20 + drift * 0.5 + spin,
                body=gx * 9 + drift * 0.4 + spin, lean=drift + gx * 2.2 + 4.0 * peek, tilt=gx * 4.0 - drift * 0.25 + 5.5 * peek,
                hip=(-drift * 0.05, 0.0), steps=(1.7 * paddle - drift * 0.2, -1.7 * paddle - drift * 0.2),
                left_foot=max(0.0, 2.0 + 1.2 * after + 0.8 * paddle), right_foot=max(0.0, 2.0 + 1.2 * after - 0.8 * paddle),
                pitch=(9 * paddle, -9 * paddle), left=hang(27 + 7 * after), right=up(4 + 22 * math.sin(s * TAU * 2.4)) if waving else hang(27 + 7 * after),
                look=(gx * 3.0, gy * 2.2 + 1.0 * abs(peek)), antenna=within(-drift * 0.9 + gx * 5.0 + after * 3.8, 24),
                blush=loving, chest=0.9 + 0.06 * breath(s), **mood)
    if loving:
        return Frame(replace(pose, beacon_colour=PINK), hearts(t, b.hover_heart / FPS))
    return Frame(pose, glitter(b, t) if spin else [])


def guest(b: Life, s: float, left: float) -> Frame:
    """Up at a session's head, s seconds there and left to go: turned to it, a hand towards it, and what it is there for: it
    calls you with the other arm, comes with both over its head when many need you, wonders, cheers or is worried."""
    d, what = b.direction, b.visiting
    on, ride, beat_ = during(s, 0.0, s + left, 0.22), math.sin(s * 4.0), math.sin(s * TAU * 2.4)
    spin = round_(b, 18.0)
    glance = during(s % 2.4, 1.3, 2.2, 0.16)  # to its head, and now and then to you
    side = d * mix(1.0, -0.15, glance)
    pose = base(b, lift=9.6 + 1.1 * ride, squash=1.02, head_y=-0.5 * math.sin(s * 4.0 - 0.9), turn=17 * side * on + spin, body=10 * d * on + spin,
                lean=2.2 * d * on, look=(3.0 * side * on, -0.4), steps=(1.2 * ride, -1.2 * ride), left_foot=2.0 + 0.7 * ride,
                right_foot=2.0 - 0.7 * ride, pitch=(7 * ride, -7 * ride), left=hang(26), right=hang(26), antenna=within(-3 * ride - 4 * d, 24))
    marks: list[Effect] = []
    grown = ease(s / 0.2) * ease(left / 0.2)
    towards = reach(55 + d * (44 + 2.5 * max(0.0, beat_)), 47 - 2 * max(0.0, beat_), front=False)
    sign = 51 - d * 38  # over its shoulder, off the head
    here = left > 0.2
    if what in ("call", "alarm"):
        many = what == "alarm"
        wave_ = up(3 + 26 * beat_)
        arms = (up(3 + 22 * beat_), up(3 - 22 * beat_)) if many else (wave_, towards) if d > 0 else (towards, wave_)
        pose = replace(pose, left=arms[0] if here else hang(26), right=arms[1] if here else hang(26), lids=eyes("wide"),
                       tilt=(3.5 * beat_ if many else -5.0 * d + 1.5 * beat_) * on, chest=1.0)
        jump_ = abs(math.sin(s * TAU * 1.2))
        marks = [Mark("bang", 51 + side_ * 38, -5 - 3 * jump_, size=1.35 + 0.15 * jump_, alpha=grown, turn=10 * side_)
                 for side_ in ((-1, 1) if many else (-d,))]
    elif what == "ask":
        chin = reach(57 - d * 3, 64)
        pose = replace(pose, left=(chin if d > 0 else towards) if here else hang(26), right=(towards if d > 0 else chin) if here else hang(26),
                       tilt=9 * d * on + 1.5 * ride, lids=eyes("big", "small") if d < 0 else eyes("small", "big"))
        marks = [Mark("ask", sign, -9 - 1.2 * math.sin(s * 4.6), size=1.0 + 0.9 * grown, alpha=grown, turn=8 * math.sin(s * 3.1))]
    elif what == "worried":
        wring, a = math.sin(s * TAU * 1.6), (s / 1.15) % 1
        pose = replace(pose, left=reach(51 + 0.9 * wring, 67 - 0.8 * wring) if here else hang(26),
                       right=reach(59 + 0.9 * wring, 67 + 0.8 * wring) if here else hang(26), tilt=3.0 * d * on, lids=eyes("worried"), chest=0.4)
        marks = [Effect("sweat", 51 - d * 33, 20 + 20 * a * a, size=0.6 + 0.4 * ease(a * 3), alpha=min(1.0, 6 * a) * (1 - a) ** 0.5 * on)]
    else:
        pose = replace(pose, left=up(-4 + 16 * beat_) if here else hang(26), right=up(-4 - 16 * beat_) if here else hang(26), tilt=3.5 * beat_ * on,
                       blush=True, **({"eyes": "star"} if spin else {"lids": eyes("happy")}))
        k = min(1.0, s / 0.7)
        marks = glitter(b, s) if spin else [
            Mark("star", 51 + side_ * (30 + 18 * k), 18 - 20 * k + 16 * k * k, size=0.8, alpha=min(1.0, 8 * k) * (1 - k), turn=side_ * 120 * k)
            for side_ in (-1, 1)] if k < 1 else []
    return Frame(pose, marks)


def across(b: Life) -> Frame:
    """Flown from one floor to another, its own way: an arc, a swoop, a look about halfway, a turn on its axis."""
    raw, d, t = min(1.0, b.beat / max(1, b.hop_for)), b.direction, b.beat / FPS
    u = max(0.0, (raw - 0.12) / 0.88)
    if raw < 0.12:
        return crouch(b, raw / 0.12)
    if raw >= 0.84:
        return Frame(brake(b, (raw - 0.84) / 0.16))
    lean = within(b.air_lean, 22) if abs(b.air_lean) > 0.6 else d * 14.0
    if b.jet_style == "hover":
        stop = during(u, 0.26, 0.74, 0.07)
        look_ = math.sin((u - 0.28) / 0.44 * TAU) * stop
        pose = cruise(b, lean * (1 - 0.75 * stop), t)
        return Frame(replace(pose, turn=pose.turn * (1 - stop) + 24 * look_, body=(pose.body or 0.0) * (1 - stop) + 10 * look_,
                             lean=pose.lean + 4 * look_, tilt=pose.tilt + 5 * look_, look=(mix(d * 2.6, 3.0 * look_, stop), 1.0 * stop),
                             lids=eyes("open" if stop > 0.4 else "happy")))
    if b.jet_style == "loop" and 0.30 <= u <= 0.70:
        pose = cruise(b, lean * 0.7, t, high=10.5, spin=d * 360.0 * ease((u - 0.30) / 0.40))
        return Frame(replace(pose, eyes="star", left=hang(54), right=hang(54), knees=0.6), glitter(b, t))
    pitch = 5.0 * math.cos(TAU * u) * d if b.jet_style == "swoop" else 0.0
    return Frame(replace(cruise(b, within(lean + pitch, 24), t), lids=eyes("happy")))
