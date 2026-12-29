"""How often Bit does what by itself in the window, lively: the one place to turn it. Each number is about how many times an
hour it comes (measured, Bit left alone in Space at 1500 x 900); a number twice as big, twice as often. What it does for news
(a call, a cheer, a visit to a session), for messages and for the mouse is not counted here. Calm has bitmoves' own lists."""

from __future__ import annotations

import random

# On its jetpack. "across": from one floor to another, its four ways (bitpet.JET_STYLES) in turn; "float": in one place in
# the air for a while; the rest are its tricks (bitstunts), never the same one twice on end, "show": two or three of them in
# a row and a bow. No flight comes right after another: a move on the floor is always between them.
FLIGHTS = {"figure8": 4, "barrel": 4, "loop": 4, "cork": 3, "dive": 3, "cut": 3, "show": 1, "float": 10, "across": 19}
ON_STAFF = 0.2  # of its tricks, how many it does sitting on its staff; all the rest, and every other flight, on its jetpack
# On the floor, with nobody at work...
ABOUT = {"walk": 54, "idle": 26, "look": 18, "sit": 20, "dangle": 7, "jump": 4, "coffee": 5, "tap": 4, "wave": 4, "whistle": 4,
         "skip": 4, "stretch": 4}
# ...and while sessions work.
AT_WORK = {"work": 46, "read": 26, "think": 21, "walk": 24, "hurry": 18, "look": 16, "idle": 12, "fix": 6, "carry": 5, "idea": 2}

# A small spell (bitspells), whether they work or not: about so many times an hour, and never so soon after another (seconds).
SPELLS, SPELLS_APART_S = 3, 12 * 60


def spell(rng: random.Random, since: float, working: bool) -> bool:
    """Whether the next move is one, the last so many seconds ago: the rest of its share of an hour comes at random."""
    moves = sum(FLIGHTS.values()) + sum((AT_WORK if working else ABOUT).values())
    waits = 3600 / SPELLS - SPELLS_APART_S
    return since >= SPELLS_APART_S and rng.random() < 3600 / moves / waits


def flying(working: bool) -> float:
    """How likely the next move flies, when the last one did not: so that flights and moves on the floor come as often as
    their numbers say."""
    return min(1.0, sum(FLIGHTS.values()) / max(1, sum((AT_WORK if working else ABOUT).values())))


def flight(rng: random.Random, last: str = "") -> str:
    """The next one; last: the trick it did last."""
    kinds = [kind for kind in FLIGHTS if kind != last]
    return rng.choices(kinds, [FLIGHTS[kind] for kind in kinds])[0]


def move(rng: random.Random, working: bool) -> str:
    table = AT_WORK if working else ABOUT
    return rng.choices(list(table), list(table.values()))[0]
