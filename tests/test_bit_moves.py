"""Bit's moves in real pixels: from one frame to the next its parts move a few pixels, never
jump, in a move and from one move into the next; a spin turns it round with its depth, not
flat as a sheet of paper; and a hurry's legs swing, they do not flicker."""

import math

from tabmancer import bitart


def test_an_arm_on_its_way_keeps_its_length_and_ends_where_it_goes():
    up, down, mug = bitart.Arm("raise", 20), bitart.Arm("hang", 8), bitart.Arm("reach", to=(66.0, 53.0))
    for side in (-1, 1):
        for a, b in ((up, down), (down, up), (up, mug), (mug, down)):
            (shoulder, elbow_a, _), (_, elbow_b, _) = bitart._arm_points(side, a), bitart._arm_points(side, b)
            assert bitart.arm_between(side, a, b, 0) == a and bitart.arm_between(side, a, b, 1) == b
            last = None
            for k in range(1, 20):
                _, elbow, hand = bitart._arm_points(side, bitart.arm_between(side, a, b, k / 20))
                upper = math.dist(shoulder, elbow)
                assert min(math.dist(shoulder, elbow_a), math.dist(shoulder, elbow_b)) - 0.01 <= upper
                assert upper <= max(math.dist(shoulder, elbow_a), math.dist(shoulder, elbow_b)) + 0.01
                if last is not None:
                    assert math.dist(last, hand) < 15, (side, a, b, k)  # on its way, step by step
                last = hand
