"""Bit's weight in the window (desktop/bitbody.py, and Life over it): each part of it on its way from one move's pose to
the next, never a jump; its feet where they were set down as it walks; the small things it does standing; and nothing
at all to draw once it is still. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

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
from tabmancer.bitart import Arm, Pose
from tabmancer.desktop import bitbody, bitfine, bitpet
from tabmancer.desktop.bitbody import Body, Gait, Glide
from tabmancer.desktop.bitfine import Fine

FLOOR = bitpet.Ledge("floor", 40.0, 0.0, 200.0)
ROOM = (260.0, 60.0)


def standing(seed: int = 1, along: float = 0.4) -> bitpet.Life:
    bit = bitpet.Life(random.Random(seed))
    bit.set_ledges((FLOOR,))
    bit.put_on("floor", along)
    bit.rest()
    settled(bit)
    return bit


def frame(bit: bitpet.Life) -> Fine:
    bit.advance(*ROOM)
    return bit.picture(bitart.ACCENT).pose


def settled(bit: bitpet.Life, most: int = 400) -> int:
    for n in range(most):
        if not bit.moving():
            return n
        bit.advance(*ROOM)
    raise AssertionError("still moving")


def hands(pose: Pose) -> list[tuple[float, float]]:
    return [bitfine.limb(side, arm, pose)[1] for side, arm in ((-1, pose.left), (1, pose.right))]


@pytest.mark.parametrize("arm", (Arm("hang", 8), Arm("hang", 50), Arm("raise", -20), Arm("raise", 24),
                                 Arm("reach", to=(47, 66), front=True), Arm("reach", to=(64, 55), front=True)))
def test_an_arm_as_angles_is_the_same_arm(arm):
    for side in (-1, 1):
        pose = Pose()
        numbers = bitbody.polar(side, arm, pose)
        back = bitbody.placed(side, numbers, arm.front)
        elbow, hand = bitfine.limb(side, arm, pose)
        assert back.to == pytest.approx(hand) and back.elbow == pytest.approx(elbow) and back.front == arm.front


def test_a_raised_arm_comes_up_past_its_side_not_through_its_body():
    body = Body()
    body.snap(Pose())
    up = Pose(left=Arm("raise", 0), right=Arm("raise", 0))
    for _ in range(40):
        body.step(up)
        left, right = hands(body.show(up))
        assert left[0] < 55 - 17 and right[0] > 55 + 17
    assert body.settled and body.show(up) == bitfine.fine(up)


def test_every_move_comes_out_of_every_other_in_one_motion():
    """The head, the body and the hands go a little further each frame, whatever comes after what."""
    names = ("idle", "wave", "work", "ask", "read", "coffee", "sit", "look", "think", "walk", "nod", "worried")
    rng = random.Random(4)
    bit = standing()
    was = bit.picture(bitart.ACCENT).pose
    for _ in range(80):
        bit.start(rng.choice(names), 30)
        for _ in range(rng.randint(3, 30)):
            now = frame(bit)
            assert abs(now.tilt - was.tilt) < 3.5 and abs(now.lean - was.lean) < 3.5, bit.action
            assert abs((now.turn - was.turn + 180) % 360 - 180) < 13, bit.action
            assert max(math.dist(a, b) for a, b in zip(hands(now), hands(was), strict=True)) < 16, bit.action
            was = now


def test_the_head_turns_first_and_the_body_after_it():
    body = Body()
    body.snap(Pose())
    aside = Pose(turn=30.0)
    behind = []
    for _ in range(40):
        body.step(aside)
        seen = body.show(aside)
        behind.append(seen.turn - (seen.body if seen.body is not None else seen.turn))
    assert max(behind[:8]) > 3 and body.settled


def test_a_foot_on_the_floor_stays_where_it_was_set_down():
    """Strolling, hurrying, running: while a foot is down it moves back under the body as fast as the body goes on."""
    for speed in (1.9, 3.0, 4.4, 8.0):
        gait, x, spots = Gait(), 0.0, []
        for n in range(90):
            x += speed
            legs = gait.step(speed)
            if n > 20:
                spots.append([(x + ahead, high) for ahead, high in zip(legs.ahead, legs.lifted, strict=True)])
        for foot in (0, 1):
            pairs = [(a[foot], b[foot]) for a, b in itertools.pairwise(spots)]
            down = [abs(b[0] - a[0]) for a, b in pairs if a[1] == b[1] == 0]
            assert down and max(down) < 0.35, (speed, max(down))
        assert all(abs(at - (22 + n) * speed) <= Gait.REACH + 0.01 for n, two in enumerate(spots) for at, _ in two)


def test_it_sets_off_and_stops_a_little_after_its_life_does_and_ends_where_that_is():
    glide, went = Glide(), []
    for n in range(60):
        went.append(glide.step(3.0 if n < 30 else 0.0))
    assert went[0] < 1.0 < went[8] and went[31] > 1.0  # neither at once
    assert all(step > -0.01 for step in went) and sum(went) == pytest.approx(90.0, abs=0.4) and glide.off == 0
    bit = standing()
    bit.start("walk", 40)
    bit.heading = (1.0, 0.0)
    for _ in range(12):
        bit.advance(*ROOM)
    assert bit.x - 3 < bit.seen() < bit.x
    settled(bit)
    assert bit.seen() == bit.x


def test_what_it_holds_is_seen_once_its_hands_are_there():
    bit = standing()
    bit.start("coffee", 60)
    seen = [frame(bit) for _ in range(20)]
    assert seen[0].prop is None and seen[-1].prop == "mug"
    first = next(pose for pose in seen if pose.prop)
    assert min(math.dist(first.prop_at, hand) for hand in hands(first)) < 9


def test_a_look_about_goes_one_way_to_its_end():
    bit = standing()
    bit.start("look", 40)
    bit.look("left", 20)
    seen = [frame(bit) for _ in range(38)]
    turned = [(now.turn + 180) % 360 - 180 for now in seen]
    assert all(now.look[0] < -2 and turn < -8 for now, turn in zip(seen[12:28], turned[12:28], strict=True))
    assert max(turned) < 2 and max(now.look[0] for now in seen) < 1  # its eyes back to normal before: never the other way


def test_however_quick_it_answers_no_part_flies_off():
    """Thrown, dropped, held and shaken: its eyes stay eyes, its hands on its arms, its body its size."""
    for start in ("fling", "drop_down", "lift"):
        bit = standing()
        bit.lift()
        bit.y -= 30.0
        if start == "fling":
            bit.fling(3.2, -1.6)
        elif start == "drop_down":
            bit.drop_down()
        for n in range(160):
            if start == "lift" and n % 9 == 0:
                bit.pull(9.0 * (-1) ** (n // 9))
            now = frame(bit)
            assert 0.7 < now.squash < 1.25 and abs(now.lean) < 60 and abs(now.tilt) < 40, (start, n)
            assert all(math.dist(hand, (55, 63)) < 60 for hand in hands(now)), (start, n)
            assert all(2 < eye.w < 6 and 0.5 < eye.h < 8 for eye in now.lids or ()), (start, n)
            assert max(abs(at) for at in now.look) < 6, (start, n)


@pytest.mark.parametrize("what", (*bitpet.FIDGETS, "shift"))
def test_standing_it_does_something_small_and_is_still_again(what, monkeypatch):
    bit = standing()
    still = bit.picture(bitart.ACCENT)
    monkeypatch.setattr(bit.rng, "choice", lambda options: what if what in options else options[-1])
    bit.stand_about()
    assert bit.moving() and bit.resting()
    seen = [frame(bit) for _ in range(10)]
    assert any(pose != still.pose for pose in seen)
    assert settled(bit) < 60
    assert (bit.picture(bitart.ACCENT) == still) == (what != "shift")  # its weight stays on that foot


def test_it_stands_quite_still_while_calm_waiting_for_you_or_looking_at_the_pointer():
    for change in ({"calm": True}, {"waiting": 1}, {"gaze": (0.5, 0.0)}):
        bit = standing()
        for name, value in change.items():
            setattr(bit, name, value)
        for _ in range(20):
            bit.stand_about()
        assert not bit.moving(), change


def test_still_it_is_the_very_picture_its_pose_asks_for():
    bit = standing()
    assert not bit.moving() and bit.picture(bitart.ACCENT) == bit.wanted()
    bit.start("wave", 20)
    settled(bit)
    assert bit.body.settled and bit.picture(bitart.ACCENT) == bit.wanted()


def test_with_no_motion_it_is_there_at_once():
    bit = standing()
    bit.start("work", 100)
    bit.at_once()
    seen = bit.picture(bitart.ACCENT).pose
    assert seen == bitfine.fine(bit.wanted().pose) and seen.prop == "laptop"


def test_eyes_change_from_open_to_glad_behind_a_blink():
    """An arc never grows out of a pane before your eyes: shut in between, it is the other one as it opens."""
    bit = standing()
    bit.start("wave", 40)
    seen = [frame(bit).lids for _ in range(12)]
    arched = [lids[0].thick > 0.5 for lids in seen if lids is not None]
    turned = arched.index(True)
    assert not any(arched[:turned]) and all(arched[turned:])
    assert seen[turned][0].h < 2.5  # it was shut as it changed


def test_a_smile_blinks_as_a_smile():
    glad = bitfine.EYES["happy"]
    shut = bitbody.shut(glad, 1.0)
    assert shut.thick > 1 and shut.h < glad.h / 3
    assert bitbody.shut(glad, 0.0) == glad
