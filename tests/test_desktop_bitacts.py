"""Bit's own moves in the window (bitacts): how long they take, that they are whole, and the signs beside it."""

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

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer import bitart, bitmoves
from tabmancer.desktop import bitacts, bitfine, bitpet
from tabmancer.desktop.bitacts import Now

FPS = bitpet.FPS
LENGTH = {"catch": bitpet.CATCH, "drop": bitpet.DROP, "petted": bitpet.PET_FRAMES, "dangle": bitpet.DANGLE_FRAMES[1]}  # the window's own


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def played(name: str, way: int = 1, slim: bool = False) -> list[bitart.Frame]:
    """A move from its start to its end, a frame at a time. Sleep goes on till it is woken: twelve seconds of it."""
    whole = min(LENGTH.get(name) or bitacts.frames(name)[0], 12 * FPS)
    return [bitacts.ACTS[name](Now(t=n / FPS, left=(whole - n) / FPS, lived=5 + n / FPS, way=way, slim=slim))
            for n in range(whole)]


@pytest.mark.parametrize("name", sorted(bitacts.ACTS))
def test_a_move_is_drawable_at_every_moment_and_both_ways(name):
    for way in (1, -1):
        for made in played(name, way):
            pose = made.pose
            assert isinstance(pose, bitfine.Fine)
            assert 0.8 < pose.squash < 1.15 and abs(pose.tilt) <= 12 and abs(pose.lean) <= 7
            assert -1 <= pose.lift < 16
            for e in made.effects:
                assert 0 <= e.alpha <= 1 and e.size > 0
                assert all(math.isfinite(value) for value in (e.x, e.y, e.size))


@pytest.mark.parametrize("name", sorted(bitacts.OWN_HOPS))
def test_a_move_that_hops_leaves_the_floor_and_is_down_again_at_its_end(name):
    lifts = [made.pose.lift for made in played(name)]
    assert max(lifts) > 5
    assert lifts[-1] == 0


def test_a_hop_gathers_first_and_lands_in_its_knees():
    first, air, landed = (bitacts.hop(u, 11.0, 0.74)[0] for u in (0.15, 0.36, 0.60))
    assert first["squash"] < 0.9 and "lift" not in first
    assert air["lift"] > 8
    assert landed["squash"] < 0.9 and "lift" not in landed


def test_at_its_laptop_it_types_reads_and_is_proud_at_the_end():
    frames = played("work")
    hands = {round(made.pose.left.to[1], 1) for made in frames}
    assert len(hands) > 4  # they move on the keys
    assert frames[-3].pose.lids == bitacts.eyes("proud")
    assert all(made.pose.prop == "laptop" for made in frames)


def test_the_mug_goes_up_to_its_face_and_steams_only_while_it_is_down():
    frames = played("coffee")
    highest = min(frames, key=lambda made: made.pose.prop_at[1])
    assert highest.pose.lids == bitacts.eyes("closed") and not highest.effects
    assert frames[1].effects


def test_no_two_zs_are_on_top_of_each_other():
    for made in played("sleep"):
        zs = sorted((e for e in made.effects if e.alpha > 0.15), key=lambda e: e.y)
        for above, below in itertools.pairwise(zs):
            assert math.dist((above.x, above.y), (below.x, below.y)) > 8


def test_on_a_slim_floor_a_move_does_not_lean_out():
    context = bitmoves.Context()
    for name in sorted(set(bitacts.ACTS) & bitpet.SLIM):
        for n in range(0, 90, 7):
            pose = bitacts.frame(name, Now(t=n / FPS, slim=True), context).pose
            assert abs(pose.tilt) <= 6 and abs(pose.lean) <= 1 and pose.squash >= 0.98


def test_a_move_without_one_of_its_own_here_is_the_terminals():
    context = bitmoves.Context(beat=9, frame=9)
    assert bitacts.frame("alarm", Now(), context) == bitmoves.frame("alarm", context)
    assert bitacts.frames("alarm") == bitmoves.TRAITS["alarm"].frames


def test_its_lamp_is_red_for_a_call_whatever_it_does():
    pose = bitacts.frame("work", Now(), bitmoves.Context(beacon_red=True, beacon=0.9)).pose
    assert pose.beacon_colour == bitart.RED and pose.beacon == 0.9


def test_a_spin_goes_all_the_way_round():
    """Its back is seen on the way, and it never goes back: seen as its body is drawn, not only as the move wants it."""
    bit = bitpet.Life(random.Random(1))
    bit.set_ledges((bitpet.Ledge("floor", 40.0, 0.0, 200.0),))
    bit.put_on("floor", 0.4)
    bit.rest()
    bit.start("spin", bitacts.frames("spin")[0])
    turns = []
    while bit.action == "spin" and len(turns) < 90:
        bit.advance(260.0, 60.0)
        turns.append(bit.picture(bitart.ACCENT).pose.turn)
    steps = [(b - a + 180) % 360 - 180 for a, b in itertools.pairwise(turns)]
    assert any(150 < turn < 210 for turn in turns)
    assert sum(steps[5:]) * bit.direction > 330 and max(abs(step) for step in steps) < 40


def test_each_call_goes_another_way():
    seen = {}
    for how in bitmoves.CALLS:
        made = bitacts.call(Now(t=0.8, left=0.8, call=how))
        seen[how] = made
        assert made.pose.lids == bitacts.eyes("wide")
    assert seen["bounce"].pose.left.kind == "raise" and seen["wave"].pose.left.kind == "hang"
    assert [e.kind for e in seen["point"].effects] == ["bang"]


def test_its_legs_hang_only_over_an_edge():
    """On a panel's head they swing over it; at the window's bottom it sits as on any floor."""
    for name, hanging in (("panel", True), (bitpet.WINDOW_FLOOR, False)):
        bit = bitpet.Life(random.Random(1))
        bit.set_ledges((bitpet.Ledge(name, 20.0, 0.0, 200.0),))
        bit.put_on(name, 0.4)
        bit.dangle()
        for _ in range(20):
            bit.advance(260.0, 60.0)
        pose = bit.wanted().pose
        assert pose.sitting and pose.dangle is hanging


def test_a_wrench_comes_down_faster_than_it_went_up_and_sparks_fly_where_it_hits():
    frames = played("fix")
    turned = [b.pose.prop_turn - a.pose.prop_turn for a, b in itertools.pairwise(frames[:22])]
    assert max(turned) > 4 * -min(turned[:12])
    assert any(e.kind == "spark" for made in frames for e in made.effects)


# --- the signs beside it --------------------------------------------------------------------------------

def inked(effect: bitart.Effect) -> list[tuple[int, int, QColor]]:
    image = QImage(200, 200, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.translate(100, 100)
    bitfine.paint_effects(p, [effect], 4.0)
    p.end()
    return [(x, y, c) for x in range(200) for y in range(200) if (c := image.pixelColor(x, y)).alpha() > 0]


@pytest.mark.parametrize("kind", sorted(bitart.EFFECT_COLOUR) + ["confetti"])
def test_a_sign_is_drawn_smooth_and_in_its_colour(qapp, kind):
    got = inked(bitart.Effect(kind, 55, 60, size=1.0))
    assert len(got) > 12
    assert len({c.alpha() for *_, c in got}) > 4  # soft edges: not whole square pixels
    want = QColor(*bitart.EFFECT_COLOUR.get(kind, bitart.EYE))
    assert any(abs(c.red() - want.red()) + abs(c.green() - want.green()) + abs(c.blue() - want.blue()) < 30
               for *_, c in got)


def test_a_sign_gone_or_of_no_size_is_not_drawn(qapp):
    assert not inked(bitart.Effect("heart", 55, 60, alpha=0.0))
    assert not inked(bitart.Effect("dust", 55, 60, size=0.0))
