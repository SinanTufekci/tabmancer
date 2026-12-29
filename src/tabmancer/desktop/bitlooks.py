"""The poses of the robot's staff as it brings sessions back (bitacts, bitair): going up, and in its hand. How it looks is bitfine's."""

from __future__ import annotations

import math
from dataclasses import replace

from ..bitart import Arm, Pose
from .bitfine import EYES, HELD, SPIRIT, Fine, fine

RAISED = Arm("bent", to=(97.0, 25.0), elbow=(99.0, 52.0))  # its arm with the staff, up


def holding(pose: Pose) -> Fine:
    """The pose with its staff in its hand, whatever that arm does."""
    return replace(fine(pose), staff=1.0)


def raising(k: float, t: float = 0.0) -> Fine:
    """The staff going up (k from 0, down, to 1, up) and held there, t seconds in: it looks up at it and leans into it."""
    k = max(0.0, min(1.0, k))
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = HELD.elbow, RAISED.elbow, HELD.to, RAISED.to
    arm = Arm("bent", to=(cx + (dx - cx) * k + 5 * math.sin(math.pi * k), cy + (dy - cy) * k), elbow=(ax + (bx - ax) * k, ay + (by - ay) * k))
    return Fine(right=arm, left=Arm(angle=8 + 44 * k + 3 * k * math.sin(t * 5)), tilt=-5 * k, lean=-3 * k, head_y=-1.5 * k,
                look=(2.5 * k, -2.4 * k), lids=(EYES["open"].to(EYES["focused"], 0.52 * k),) * 2, staff=1.0,
                beacon=0.6 + 0.4 * k, chest=0.6 + 0.4 * k)


__all__ = ["RAISED", "SPIRIT", "holding", "raising"]
