"""Tabmancer coming down from high up (bitair.knelt): on one knee, and less of it the less high; never when it is calm or in
your way. Skipped without the desktop extra."""

import importlib
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from tabmancer import bitart
from tabmancer.desktop import bitpet

ROOM = (260.0, 140.0)


def fallen(high: float, **more) -> bitpet.Life:
    """Just down again from so high."""
    bit = bitpet.Life(random.Random(3))
    bit.set_ledges((bitpet.Ledge("a", 120.0, 0.0, 260.0, more.pop("slim", False)),))
    bit.put_on("a", 0.4)
    bit.rest()
    for name, value in more.items():
        setattr(bit, name, value)
    bit.lift()
    bit.y -= high
    bit.drop_down()
    for _ in range(300):
        bit.advance(*ROOM)
        if bit.action != "fall":
            return bit
    raise AssertionError("still falling")


def rest_of(bit: bitpet.Life) -> list:
    seen = [bit.picture(bitart.ACCENT).pose]
    while bit.land_bounce:
        bit.advance(*ROOM)
        seen.append(bit.picture(bitart.ACCENT).pose)
    return seen


@pytest.mark.parametrize(("high", "cool"), ((10.0, 0.0), (35.0, 0.5), (90.0, 1.0)))
def test_the_higher_it_came_from_the_more_of_a_landing_it_is(high, cool):
    bit = fallen(high)
    assert bit.land_cool == cool and bit.land_bounce == (bitpet.KNEEL[cool] if cool else bitpet.LAND_FRAMES)
    assert bitpet.KNEEL[1.0] / bitpet.FPS == pytest.approx(0.8)


def test_from_high_up_it_kneels_its_cape_comes_after_it_its_eyes_light_and_it_stands():
    seen = rest_of(fallen(90.0))
    assert max(pose.hip[1] for pose in seen) > 5 and seen[1].blown[1] < -0.5  # down on its knee, its cape still up
    assert abs(seen[-6].blown[1]) < 0.5 and max(pose.flare for pose in seen) > 1.5
    assert abs(seen[-1].hip[1]) < 1.5


def test_with_somebody_waiting_it_is_short_and_calm_or_on_a_slim_floor_there_is_none():
    assert fallen(90.0, waiting=1).land_for == bitpet.KNEEL[0.5]
    assert fallen(90.0, slim=True).land_cool == 0
    bit = fallen(90.0, calm=True)
    assert bit.land_cool == 0 and bit.land_bounce == 0


def test_it_can_be_picked_up_or_called_while_it_kneels():
    for how in (bitpet.Life.lift, lambda bit: bit.set_mood(0, 1)):
        bit = fallen(90.0)
        bit.advance(*ROOM)
        how(bit)
        assert bit.action in ("held", "call") and bit.land_bounce == 0


def test_a_hard_throw_ends_on_its_knee_and_a_trick_of_its_own_does_not():
    for thrown in (True, False):
        bit = fallen(5.0)
        bit.rest()
        if thrown:
            bit.lift()
            bit.y -= 60
            bit.fling(6.0, -4.0)
        else:
            assert bit.start_trick(*ROOM, "loop")
        for _ in range(900):
            if bit.action not in bitpet.FLYING:
                break
            bit.flying(*ROOM, 1 / 60)
        assert (bit.land_cool > 0) == thrown
