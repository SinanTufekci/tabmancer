"""Bit off the floor (bitair): every way it gets there drawn whole and in one motion, turns that go all the way round, a
landing that ends standing, and a session's red lamp kept in flight. Skipped without the desktop extra."""

import importlib
import itertools
import math
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from tabmancer import bitart
from tabmancer.desktop import bitair, bitpet
from tabmancer.desktop.bitfine import Fine

WIDE, HIGH = 260.0, 120.0
FLOORS = (bitpet.Ledge("a", 40.0, 0.0, 60.0), bitpet.Ledge("b", 90.0, 80.0, 200.0),
          bitpet.Ledge(bitpet.WINDOW_FLOOR, HIGH, 0.0, WIDE))


def standing(seed: int = 3) -> bitpet.Life:
    bit = bitpet.Life(random.Random(seed))
    bit.set_ledges(FLOORS)
    bit.put_on("b", 0.4)
    bit.rest()
    return bit


def drop(bit):
    bit.lift()
    bit.y -= 62.0
    bit.drop_down()


def throw(bit):
    bit.lift()
    bit.y -= 40.0
    bit.fling(3.2, -1.6)


def at_the_wall(bit):
    bit.lift()
    bit.x, bit.y = 200.0, bit.y - 30.0
    bit.fling(6.0, -1.0)


def trick(bit):
    assert bit.start_trick(WIDE, HIGH)


WAYS = {
    "held": lambda bit: bit.lift(), "drop": drop, "throw": throw, "wall": at_the_wall, "trick": trick,
    "hop": lambda bit: bit.hop_to((90.0, HIGH), bitpet.WINDOW_FLOOR, jetpack=False),
    **{f"flight {style}": lambda bit, style=style: bit.hop_to((20.0, 40.0), "a", style=style) for style in bitpet.JET_STYLES},
    "hover": lambda bit: bit.start_hover(WIDE, HIGH, air_spot=(120.0, 40.0), hold_frames=130),
}


def flown(name: str, frames: int = 420) -> list[tuple[str, Fine, list]]:
    """It goes up that way, and what is seen till it stands again (held: for a while, pulled about)."""
    bit, seen = standing(), []
    WAYS[name](bit)
    for n in range(frames):
        if name == "held" and n % 20 < 6:
            bit.pull(4.0 if n % 40 < 20 else -4.0)
        bit.advance(WIDE, HIGH)
        made = bit.picture(bitart.ACCENT)
        seen.append((bit.action, made.pose, made.effects))
        if name != "held" and bit.resting() and not bit.moving():
            break
    return seen


@pytest.mark.parametrize("name", sorted(WAYS))
def test_it_is_whole_at_every_moment_and_stands_at_the_end(name):
    seen = flown(name)
    for action, pose, effects in seen:
        assert 0.75 < pose.squash < 1.25 and abs(pose.tilt) < 24 and abs(pose.lean) < 32, action
        assert abs(pose.steps[0]) < 14 and abs(pose.steps[1]) < 14, action
        for e in effects:
            assert 0 <= e.alpha <= 1 and all(math.isfinite(value) for value in (e.x, e.y, e.size)), (action, e)
    if name != "held":
        assert seen[-1][0] == bitpet.REST and seen[-1][1].lift == 0


@pytest.mark.parametrize("name", sorted(WAYS))
def test_nothing_jumps_from_one_frame_to_the_next(name):
    for (was, a, _), (now, b, _) in itertools.pairwise(flown(name)):
        assert abs((b.turn - a.turn + 180) % 360 - 180) < 42, (was, now)
        assert abs(b.tilt - a.tilt) < 9 and abs(b.lean - a.lean) < 12, (was, now)
        assert abs(b.lift - a.lift) < 7, (was, now)


def test_a_loop_shows_its_back_and_does_not_turn_again():
    turns = [pose.turn % 360 for action, pose, _ in flown("flight loop") if action == "hop"]
    steps = [(b - a + 180) % 360 - 180 for a, b in itertools.pairwise(turns)]
    assert any(150 < turn < 210 for turn in turns)
    assert 300 < abs(sum(steps)) < 420


def test_held_still_it_looks_up_at_you_and_shaken_it_sees_stars():
    bit = standing()
    bit.lift()
    for _ in range(40):
        bit.advance(WIDE, HIGH)
    still = bitair.held(bit).pose
    assert still.look[1] < -1.5 and still.left.kind == "hang"
    bit.drag_shake = 3.0
    shaken = bitair.held(bit)
    assert shaken.pose.eyes == "dizzy" and [e.kind for e in shaken.effects] == ["star"] * 3


def test_under_way_it_lies_into_the_wind_and_its_legs_trail():
    bit = standing()
    for lean in (18.0, -18.0):
        pose = bitair.cruise(bit, lean, 1.0)
        assert pose.lean * lean > 0 and pose.tilt * lean < 0
        assert pose.steps[0] * lean < 0 and pose.steps[1] * lean < 0


def test_a_session_waiting_keeps_its_lamp_red_in_flight():
    bit = standing()
    assert bitair.cruise(bit, 5.0, 1.0).beacon_colour == bitart.ACCENT
    bit.set_mood(0, 1)
    assert bitair.cruise(bit, 5.0, 1.0).beacon_colour == bitart.RED


def test_a_landing_sinks_and_is_over_when_its_frames_are():
    bit = standing()
    bit.land_impact, bit.land_bounce = 1.4, bitpet.LAND_FRAMES
    first, puffs = bitair.landed(bit, bitpet.LAND_FRAMES)
    assert first["squash"] < 0.87 and len(puffs) == 2
    bit.land_bounce = 1
    last, puffs = bitair.landed(bit, bitpet.LAND_FRAMES)
    assert last["squash"] == pytest.approx(1.0)
