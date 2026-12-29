"""Bit in the window (desktop/bitpet.py): its life a frame at a time, wandering a whole area in two directions;
its pictures made once; its timers, which run only while it moves and are single shots while it stands still; the
window it lives on (Stage): a click only on its own pixels, dragged anywhere and wandering on from there, where it
was dropped kept; the news, which sends it to a card or a row (a call there, a card's picture carried to its new
place). Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import dataclasses
import importlib
import itertools
import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPixmap, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QStatusBar, QWidget

from tabmancer import bitart, bitmoves
from tabmancer.config import merge_json, read_json
from tabmancer.desktop import bitacts, bitfine, bitoften, bitpet, bitspeech, look
from tabmancer.sessions import Exit, Session, Status

look.fonts_for_offscreen()
ACCENT = bitpet.rgb(look.ACCENT)
WIDE, HIGH = 120.0, 60.0  # octant pixels of an area Bit's top left goes in


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def life(seed: int = 1) -> bitpet.Life:
    return bitpet.Life(random.Random(seed))


def live_out(bit: bitpet.Life, most: int = 3000) -> int:
    """Frames till Bit stands still again (each drawn, as the window does)."""
    for n in range(most):
        if not bit.moving():
            return n
        bit.advance(WIDE, HIGH)
        bit.picture(ACCENT)
    raise AssertionError(f"still moving after {most} frames: {bit.action}")


# --- its life ------------------------------------------------------------------------------------------------

# Floors as Bit's area has them (octant pixels for Bit's top left; Bit is 22 across): a and b side by side at the
# same height (a panel's end 2 apart), c under b, too far down to hop up from onto a, and the window's bottom.
A = bitpet.Ledge("a", 10.0, 0.0, 40.0)
B = bitpet.Ledge("b", 10.0, 64.0, 98.0)
C = bitpet.Ledge("c", 50.0, 64.0, 98.0)
BOTTOM = bitpet.Ledge(bitpet.WINDOW_FLOOR, HIGH, 0.0, WIDE)
FLOORS = (A, B, C, BOTTOM)


def on(ledge: bitpet.Ledge, x: float, seed: int = 1, floors=FLOORS) -> bitpet.Life:
    """Bit standing on a floor at x."""
    bit = life(seed)
    bit.set_ledges(floors)
    assert bit.put_on(ledge.name, ledge.along(x))
    return bit


def test_a_stroll_goes_along_its_floor_and_ends_standing_still(monkeypatch):
    monkeypatch.setattr(bitpet, "HOP_CHANCE", 0.0)
    bit = on(B, 80.0, seed=4)
    while not bit.speed():
        bit.rest()
        bit.next_move(WIDE, HIGH)
    assert bit.heading in ((1.0, 0.0), (-1.0, 0.0))
    seen = set()
    for _ in range(bit.left):
        bit.advance(WIDE, HIGH)
        seen.add(round(bit.x))
        assert bit.y == B.y and B.left <= bit.x <= B.right and bit.on == "b"
    assert len(seen) > 5  # it went somewhere
    live_out(bit)
    assert bit.resting() and not bit.moving()
    first = bit.picture(ACCENT)
    assert bit.picture(ACCENT) == first  # still: the same picture, frame after frame


def test_a_stroll_turns_back_at_its_floors_ends_with_none_going_on_past_them_or_while_calm():
    bit = on(C, C.left + 0.1)
    bit.start("walk", 400)
    bit.heading = (-1.0, 0.0)
    bit.advance(WIDE, HIGH)
    bit.advance(WIDE, HIGH)
    assert bit.heading == (1.0, 0.0) and bit.direction == 1 and bit.on == "c"  # a is too far up from c
    bit = on(B, B.right - 0.1)
    bit.start("walk", 400)
    bit.heading = (1.0, 0.0)
    for _ in range(3):
        bit.advance(WIDE, HIGH)
    assert bit.heading == (-1.0, 0.0) and bit.direction == -1  # nothing on past b's right end
    calm = on(B, B.left + 0.1)
    calm.calm = True
    calm.start("walk", 400)
    calm.heading = (-1.0, 0.0)
    for _ in range(40):
        calm.advance(WIDE, HIGH)
        assert calm.on == "b" and calm.action != "hop"  # calm: no hops onto a


def test_at_its_floors_end_bit_may_hop_onto_one_going_on_past_it(monkeypatch):
    """A floor going on past the end Bit strolls to (its near end within HOP_REACH, no more than HOP_UP_MOST
    above): a hop onto it, arcing over the gap; then Bit stands there."""
    monkeypatch.setattr(bitpet, "HOP_CHANCE", 1.0)
    bit = on(B, B.left + 0.5)
    bit.start("walk", 400)
    bit.heading = (-1.0, 0.0)
    path = []
    for _ in range(200):
        bit.advance(WIDE, HIGH)
        path.append((bit.action, bit.x, bit.y))
        if bit.action != "hop" and bit.on == "a":
            break
    hops = [(x, y) for action, x, y in path if action == "hop"]
    assert hops and min(y for _, y in hops) < A.y - 1  # up over the gap...
    assert bit.on == "a" and bit.y == A.y and bit.x == pytest.approx(A.right - 4) and bit.resting()  # ...onto a
    assert bit.direction == -1
    for far in (bitpet.Ledge("far", 10.0, 0.0, 64.0 - 22 - bitpet.HOP_REACH - 1),  # its end too far
                bitpet.Ledge("high", 10.0 - bitpet.HOP_UP_MOST - 1, 0.0, 40.0)):  # too far up
        lone = on(B, B.left + 0.5, floors=(far, B))
        lone.start("walk", 400)
        lone.heading = (-1.0, 0.0)
        for _ in range(3):
            lone.advance(WIDE, HIGH)
        assert lone.on == "b" and lone.heading == (1.0, 0.0), far.name


def test_over_many_strolls_bit_walks_all_along_its_floor(monkeypatch):
    monkeypatch.setattr(bitpet, "HOP_CHANCE", 0.0)
    bit = on(B, 80.0, seed=7)
    xs = []
    for _ in range(300):
        bit.next_move(WIDE, HIGH)
        live_out(bit)
        xs.append(bit.x)
        assert bit.y == B.y
    span = B.right - B.left
    assert min(xs) < B.left + span * 0.2 and max(xs) > B.right - span * 0.2


def test_told_of_no_floor_bit_walks_its_areas_bottom():
    bit = life(4)
    bit.x, bit.y = 60.0, 30.0
    bit.next_move(WIDE, HIGH)
    assert bit.on == "" and bit.y == HIGH and [(ledge.left, ledge.right) for ledge in bit.ledges] == [(0.0, WIDE)]


def test_with_no_room_bit_looks_about_instead_of_strolling():
    bit = life()
    for _ in range(40):
        bit.next_move(5.0, 5.0)  # any place picked is nearer than LEAST_ROOM
        assert not bit.speed()
        bit.rest()


def test_a_call_starts_with_the_first_session_waiting_and_ends_with_the_last():
    bit = life()
    assert bit.set_mood(working=2, waiting=0)  # news
    assert bit.resting()
    assert bit.set_mood(working=2, waiting=1) and bit.action == "call" and bit.eyes == "alarm"
    assert not bit.set_mood(working=2, waiting=1)  # the same: no news
    assert bit.set_mood(working=2, waiting=0) and bit.resting()
    bit.call()
    calls = bit.calls
    live_out(bit)
    assert bit.calls == calls + 1  # the next call goes another way (bitmoves.CALLS)


def test_calm_never_leaves_the_ground_and_moves_as_bitmoves_calm_says():
    bit = life()
    bit.calm = True
    bit.click(0.0)
    assert bit.action == bitmoves.CALM["jump"]
    for _ in range(40):
        bit.advance(WIDE, HIGH)
        assert bit.height == 0
    bit.start("cheer", 40)
    assert bit.action == bitmoves.CALM["cheer"]


def test_three_quick_clicks_make_bit_dizzy_and_one_hops():
    bit = life()
    bit.click(0.0)
    assert bit.action == "jump"
    heights = []
    for _ in range(20):
        bit.advance(WIDE, HIGH)
        heights.append(bit.picture(ACCENT).pose.lift)
    assert max(heights) > 5  # off the ground, and down again
    bit.click(10.0)
    bit.click(10.5)
    bit.click(11.0)
    assert bit.action == "dizzy"


def test_quiet_bit_yawns_nods_off_and_sleeps_still_till_a_click_wakes_it():
    bit = life()
    bit.doze()
    actions = []
    for _ in range(400):
        bit.advance(WIDE, HIGH)
        bit.picture(ACCENT)
        actions.append(bit.action)
        if bit.action == "sleep" and not bit.moving():
            break
    assert "yawn" in actions and "nod" in actions and bit.action == "sleep" and not bit.moving()
    bit.click(0.0)
    assert bit.action == "wake" and bit.moving()


def test_a_run_goes_along_its_floor_to_its_place_calls_there_and_stays_after():
    bit = on(B, 66.0)
    bit.run_to((96.0, B.y), "call")
    assert bit.action == "hurry" and bit.speed() == bitpet.TRIP["hurry"] and bit.direction == 1
    frames = 0
    while bit.goal is not None:
        bit.advance(WIDE, HIGH)
        frames += 1
        assert bit.y == B.y
    assert (bit.x, bit.y) == pytest.approx((96.0, B.y)) and bit.action == "call"
    assert frames <= 30 / bitpet.TRIP["hurry"] + 10  # it comes to a stop there
    bit.waiting = 1
    live_out(bit)
    assert (bit.x, bit.y) == pytest.approx((96.0, B.y))  # needed: it stays there, calling again
    bit.set_mood(0, 0)
    live_out(bit)
    assert (bit.x, bit.y) == pytest.approx((96.0, B.y)) and bit.resting()  # no home: it wanders on from there
    bit.run_to((70.0, B.y), "cheer")
    assert bit.direction == -1


def test_a_run_to_another_floor_goes_along_this_one_hops_onto_that_one_and_on_along_it():
    """From c, under b, to a place on a: along c to where a is nearest, a hop up onto a (any height, for the
    news), along a to the place, and the call there."""
    bit = on(C, 90.0)
    bit.run_to((10.0, A.y), "call")
    seen = []
    for _ in range(2000):
        bit.advance(WIDE, HIGH)
        seen.append((bit.action, bit.on, bit.x, bit.y))
        if bit.action == "call":
            break
    order = [action for n, (action, *_) in enumerate(seen) if n == 0 or seen[n - 1][0] != action]
    assert order == ["hurry", "hop", "hurry", "call"]
    assert all(on_ == "c" and y == C.y for action, on_, _, y in seen[:5])
    took_off = next(n for n, (action, *_) in enumerate(seen) if action == "hop")
    assert seen[took_off][2] == pytest.approx(C.left)  # off c's end nearest a...
    hop = [y for action, _, _, y in seen if action == "hop"]
    assert min(hop) < A.y  # ...up over a's floor and down onto it
    assert bit.on == "a" and (bit.x, bit.y) == pytest.approx((10.0, A.y))


def test_a_card_caught_is_carried_to_its_new_place_put_down_and_cheered_there():
    bit = on(B, 70.0)
    bit.fetch((96.0, B.y), (66.0, B.y))
    seen = []
    for _ in range(3000):
        if not bit.moving():
            break
        bit.advance(WIDE, HIGH)
        pose = bit.picture(ACCENT).pose
        seen.append((bit.action, (round(bit.x, 1), round(bit.y, 1)), bit.holding(), pose.prop))
    order = [action for n, (action, *_) in enumerate(seen) if n == 0 or seen[n - 1][0] != action]
    assert order[:4] == ["hurry", "catch", "carry", "drop"] and order[4] in bitmoves.CHEERS
    assert order[-1] == bitpet.REST and (bit.x, bit.y) == pytest.approx((66.0, B.y))
    assert {at for action, at, *_ in seen if action == "catch"} == {(96.0, B.y)}
    assert {at for action, at, *_ in seen if action == "drop"} == {(66.0, B.y)}
    assert all(held == (action in ("catch", "carry", "drop")) for action, _, held, _ in seen)
    assert all(prop is None for action, _, _, prop in seen if action == "carry")  # its hands hold the card, no box


def test_a_card_carried_to_another_floor_stays_in_its_hands_over_the_hop():
    bit = on(B, 70.0)
    bit.fetch((90.0, B.y), (20.0, A.y))
    seen = []
    for _ in range(3000):
        if not bit.moving():
            break
        bit.advance(WIDE, HIGH)
        seen.append((bit.action, bit.holding()))
    order = [action for n, (action, _) in enumerate(seen) if n == 0 or seen[n - 1][0] != action]
    assert order[:6] == ["hurry", "catch", "carry", "hop", "carry", "drop"]
    assert all(held for action, held in seen if action == "hop")
    assert bit.on == "a" and (bit.x, bit.y) == pytest.approx((20.0, A.y))


def test_a_planned_run_keeps_the_call_for_where_it_goes():
    bit = life()
    bit.planned = True
    bit.set_mood(0, 1)
    assert bit.resting()  # no call where it stands first
    bit.planned = False
    bit.set_mood(0, 0)
    bit.set_mood(0, 1)
    assert bit.action == "call"


def test_a_run_to_call_is_off_once_nobody_needs_you_any_more():
    """The session answered while Bit ran to call there: no call where it gets to; it stands, and wanders on."""
    bit = on(BOTTOM, 0.0)
    bit.planned = True
    bit.set_mood(0, 1)
    bit.planned = False
    bit.run_to((100.0, HIGH), "call")
    for _ in range(5):
        bit.advance(WIDE, HIGH)
    assert bit.action == "hurry" and bit.then == "call"
    bit.set_mood(0, 0)
    assert bit.goal is None and bit.then == bitpet.REST and bit.resting()
    seen = set()
    for _ in range(500):
        bit.advance(WIDE, HIGH)
        seen.add(bit.action)
    assert "call" not in seen


def test_answered_while_bit_flies_there_it_lands_first_and_never_jumps_to_its_floor():
    bit = on(FLOORS[0], FLOORS[0].left + 2)
    far = FLOORS[-1]
    bit.set_mood(1, 1)
    bit.run_to((far.right, far.y), "call")
    for _ in range(400):
        if bit.action == "hop":
            break
        bit.advance(400, 300)
    assert bit.action == "hop" and bit.hop_for <= bitpet.NEWS_FRAMES
    for _ in range(4):
        bit.advance(400, 300)
    bit.set_mood(1, 0)  # answered
    assert bit.action == "hop" and bit.then == bitpet.REST
    was = (bit.x, bit.y)
    while bit.action == "hop":
        bit.advance(400, 300)
        assert abs(bit.x - was[0]) + abs(bit.y - was[1]) < 14
        was = (bit.x, bit.y)
    assert bit.resting() and bit.on == far.name


def test_another_move_calls_the_run_off_and_lets_the_cards_picture_go():
    bit = on(BOTTOM, 0.0)
    bit.fetch((100.0, HIGH), (20.0, HIGH))
    for _ in range(5):
        bit.advance(WIDE, HIGH)
    bit.click(0.0)
    assert bit.action == "jump" and bit.goal is None and bit.then == bitpet.REST and bit.to is None
    carrying = on(BOTTOM, 100.0)
    carrying.carrying = True
    carrying.run_to((20.0, HIGH), "drop")
    assert carrying.action == "carry" and carrying.holding()
    carrying.set_mood(0, 1)  # a session needing you comes first
    assert carrying.action == "call" and not carrying.holding() and carrying.goal is None


def test_calm_runs_walking():
    bit = on(BOTTOM, 0.0)
    bit.calm = True
    bit.run_to((100.0, HIGH), "cheer")
    assert bit.action == "walk" and bit.speed() == bitpet.TRIP["walk"]


def test_held_in_the_hand_bit_tucks_its_legs_and_no_call_starts_till_it_is_put_down():
    bit = on(B, 70.0)
    bit.run_to((90.0, B.y), "call")
    bit.lift()
    assert bit.action == "held" and bit.goal is None and bit.on is None and bit.moving() and not bit.speed()
    tucked = bit.picture(ACCENT).pose
    assert bit.set_mood(0, 1) and bit.action == "held"  # news, but no call in the hand
    bit.x, bit.y = 30.0, 33.0
    for _ in range(30):
        bit.advance(WIDE, HIGH)
    assert bit.action == "held" and (bit.x, bit.y) == (30.0, 33.0)  # it goes only where the hand takes it
    bit.land()
    assert bit.resting() and bit.antenna_speed != 0 and bit.moving()  # the antenna wobbles on landing
    live_out(bit)
    assert bit.picture(ACCENT).pose != tucked


def drop_from(x: float, y: float, floors=FLOORS) -> bitpet.Life:
    bit = on(floors[0], floors[0].left, floors=floors)
    bit.lift()
    bit.x, bit.y = x, y
    bit.drop_down()
    return bit


def test_dropped_bit_falls_onto_the_floor_under_it_slow_at_first_then_faster():
    """Let go between b and c: it falls straight onto c, each frame further than the last (no further than
    FALL_MOST), and stands there, the antenna wobbling."""
    bit = drop_from(80.0, 20.0)
    assert bit.action == "fall" and bit.on is None and bit.fall_to == "c" and bit.moving()
    ys = [bit.y]
    while bit.action == "fall":
        bit.advance(WIDE, HIGH)
        ys.append(bit.y)
        bit.picture(ACCENT)
    steps = [b - a for a, b in itertools.pairwise(ys[:-1])]  # the last: onto its floor
    assert all(later > sooner for sooner, later in itertools.pairwise(steps) if later < bitpet.FALL_MOST)
    assert max(steps) <= bitpet.FALL_MOST
    assert bit.on == "c" and (bit.x, bit.y) == (80.0, C.y) and bit.resting() and bit.antenna_speed != 0


def test_dropped_beside_a_floor_bit_drifts_onto_it_as_it_falls_and_off_every_one_onto_the_windows_bottom():
    bit = drop_from(98.0 + 8, 20.0)  # half of Bit still over c's end: onto c, drifting in
    for _ in range(200):
        bit.advance(WIDE, HIGH)
    assert bit.on == "c" and bit.x == C.right
    bit = drop_from(115.0, 20.0)  # past every panel: the window's bottom
    for _ in range(200):
        bit.advance(WIDE, HIGH)
    assert bit.on == bitpet.WINDOW_FLOOR and bit.y == HIGH and bit.x == 115.0


def test_dropped_under_every_floor_bit_hops_up_onto_the_nearest():
    bit = drop_from(80.0, 55.0, floors=(A, B, C))
    assert bit.action == "hop" and bit.hop is not None and bit.hop[2] == "c"
    for _ in range(200):
        bit.advance(WIDE, HIGH)
    assert bit.on == "c" and bit.y == C.y and bit.resting()


def test_with_motion_off_a_drop_is_on_its_floor_at_once():
    bit = on(A, 0.0)
    bit.lift()
    bit.x, bit.y = 80.0, 20.0
    assert bit.fall_now() == "c" and (bit.x, bit.y) == (80.0, C.y) and bit.resting()


def test_its_floor_moved_bit_stays_as_far_along_it_and_its_floor_gone_it_falls_onto_the_one_under_it():
    bit = on(B, 81.0)  # half along
    moved = bitpet.Ledge("b", 12.0, 70.0, 110.0)
    bit.set_ledges((A, moved, C, BOTTOM))
    assert (bit.x, bit.y) == (90.0, 12.0) and bit.on == "b"
    bit.set_ledges((A, C, BOTTOM))  # b's panel closed
    assert bit.action == "fall" and bit.fall_to == "c"
    for _ in range(200):
        bit.advance(WIDE, HIGH)
    assert bit.on == "c" and bit.y == C.y
    bit.set_ledges(())  # none told: as it is
    assert bit.on == "c" and bit.y == C.y


@pytest.mark.parametrize("along", [0.05, 0.5, 0.95])
def test_a_bar_growing_under_bit_does_not_carry_it_along_and_one_shrinking_takes_it_in(along):
    window, dock = bitpet.Ledge(bitpet.WINDOW_FLOOR, 290.0, 0.0, 500.0), bitpet.Ledge("bar", 274.0, 200.0, 280.0)
    life = bitpet.Life(random.Random(1))
    life.set_ledges([dock, window])
    life.put_on("bar", along)
    stood = life.x
    for more in (0.2, 5, 12.5, 20, 20.2, 9, 0):  # its word comes out, and goes in again
        life.set_ledges([dataclasses.replace(dock, left=200.0 - more, right=280.0 + more), window])
        assert (life.x, life.on) == (stood, "bar")
    short = dataclasses.replace(dock, left=220.0, right=260.0)
    life.set_ledges([short, window])
    assert life.x == short.holds(stood)
    moved = dataclasses.replace(short, left=120.0, right=160.0)  # the bar itself elsewhere: Bit goes with it
    before = short.along(life.x)
    life.set_ledges([moved, window])
    assert moved.along(life.x) == pytest.approx(before)


def test_a_hop_onto_a_floor_gone_meanwhile_falls_onto_the_one_under_where_it_came_down(monkeypatch):
    monkeypatch.setattr(bitpet, "HOP_CHANCE", 1.0)
    bit = on(B, B.left + 0.5)
    bit.start("walk", 400)
    bit.heading = (-1.0, 0.0)
    for _ in range(5):
        bit.advance(WIDE, HIGH)
        if bit.action == "hop":
            break
    assert bit.action == "hop"
    bit.set_ledges((B, C, BOTTOM))  # a's panel closed mid-hop
    for _ in range(400):
        bit.advance(WIDE, HIGH)
    assert bit.on == bitpet.WINDOW_FLOOR and bit.resting()


def test_a_still_bit_is_one_picture_made_once(qapp):
    sprites = bitpet.Sprites()
    bit = life()
    key, first = sprites.get(bit.picture(ACCENT))
    again_key, again = sprites.get(bit.picture(ACCENT))
    assert again_key == key and again is first and len(sprites.kept) == 1
    logical = first.deviceIndependentSize()
    box = QRect(0, 0, bitpet.SPRITE_W, bitpet.SPRITE_H)  # its own; its picture reaches out of it, for light and flames
    assert box.size() == QSize(66, 48) and logical.toSize() == bitfine.around(box).size()
    assert first.devicePixelRatio() == bitpet.RENDER_SCALE
    image = first.toImage()
    assert image.pixelColor(0, 0).alpha() == 0  # clear where nothing is drawn
    assert any(image.pixelColor(x, y).alpha() == 255 for x in range(image.width()) for y in range(image.height()))
    bit.blink()
    blink_key, _ = sprites.get(bit.picture(ACCENT))
    assert blink_key != key


def test_b_choice_is_the_terminals_mascot_setting(qapp):
    assert bitpet.saved_way() == "pixels"  # none saved: lively
    for saved, way in (("blocks", "pixels"), ("pixels", "pixels"), ("calm", "calm"), ("away", "away"),
                       (False, "away")):
        merge_json("config.json", mascot=saved)
        assert bitpet.saved_way() == way
    assert [bitpet.next_way(w) for w in bitpet.WAYS] == ["calm", "away", "pixels"]
    assert bitpet.save_way("calm") and read_json("config.json")["mascot"] == "calm"


def test_where_it_was_dropped_is_kept_as_its_floor_and_how_far_along_and_anything_else_reads_as_home():
    assert bitpet.saved_place() == bitpet.HOME
    merge_json("config.json", pet="perch", bit_at=[0.5, 0.5])  # the old choice and 2D place: ignored
    assert bitpet.saved_place() == bitpet.HOME
    for bad in (["dock-teams"], ["dock-teams", 1.5], ["dock-teams", -0.1], ["", 0.5], [3, 0.5], ["dock-teams", True],
                ["dock-teams", "0.5"], {"dock-teams": 0.5}, None, ["dock-teams", 0.1, 0.2]):
        merge_json("config.json", bit_on=bad)
        assert bitpet.saved_place() == bitpet.HOME, bad
    assert bitpet.save_place("dock-preview", 1.7) and read_json("config.json")["bit_on"] == ["dock-preview", 1.0]
    assert bitpet.saved_place() == ("dock-preview", 1.0)
    assert read_json("config.json")["pet"] == "perch" and read_json("config.json")["bit_at"] == [0.5, 0.5]


# --- on a window ---------------------------------------------------------------------------------------------


class Takes(QWidget):
    """What lies under Bit (a table, a panel): the clicks it took."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.clicks = 0

    def mousePressEvent(self, event) -> None:
        self.clicks += 1


def area_of(host: QMainWindow) -> QRect:
    """The stand-in window's area, as the main window's (bit_area): under its top bar, over its key bar."""
    top = host.menuWidget().geometry().bottom() + 1
    return QRect(0, top, host.width(), host.statusBar().geometry().top() - top)


def in_window(host: QMainWindow, widget: QWidget) -> QRect:
    return QRect(widget.mapTo(host, QPoint(0, 0)), widget.size())


def floor_of(host: QMainWindow, name: str) -> int:
    """Where Bit's feet go on a panel: its content's top, under its title strip (bitpet.FLOOR)."""
    return in_window(host, host.docks[name].widget()).top()


def feet(pet: bitpet.Pet) -> int:
    return pet.at.bottom() + 1


@pytest.fixture
def stage(qapp):
    """A window as the main window has it, stood in for: a top bar, a key bar, the panels all docks (the Sessions
    list with the Team panel a tab behind it and Bit's panel under it, the Preview beside them); Bit on the
    window. Closed after the test."""
    made = []

    def make(width: int = 900, height: int = 520, home: bool = True) -> tuple[QMainWindow, bitpet.Pet, Takes]:
        if home and (read_json("config.json") or {}).get("bit_on") is None:
            merge_json("config.json", bit_on=["dock-teams", 0.0])  # most tests start it on the panel under the list
        host = QMainWindow()
        top = Takes()
        top.setFixedHeight(40)
        host.setMenuWidget(top)
        keys = QStatusBar()
        keys.setFixedHeight(30)
        host.setStatusBar(keys)
        middle = QWidget()
        middle.setMaximumSize(0, 0)
        host.setCentralWidget(middle)
        host.setDockNestingEnabled(True)
        docks = {}
        for name in ("Sessions", "Team", "Teams", "Preview"):
            dock = QDockWidget(name, host)
            dock.setObjectName(f"dock-{name.lower()}")
            docks[name] = dock
        table, preview = Takes(), Takes()
        pet = bitpet.Pet(look.ACCENT, seed=3, parent=host)
        docks["Sessions"].setWidget(table)
        docks["Team"].setWidget(QWidget())
        under = Takes()  # a panel under the Sessions list, as Bit's was: a floor of its own
        under.setMinimumHeight(60)
        docks["Teams"].setWidget(under)
        docks["Preview"].setWidget(preview)
        host.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, docks["Sessions"])
        host.splitDockWidget(docks["Sessions"], docks["Preview"], Qt.Orientation.Horizontal)
        host.splitDockWidget(docks["Sessions"], docks["Teams"], Qt.Orientation.Vertical)
        host.tabifyDockWidget(docks["Sessions"], docks["Team"])
        docks["Sessions"].raise_()
        host.resize(width, height)
        host.docks, host.preview = docks, preview
        host.resizeDocks([docks["Sessions"], docks["Teams"]], [height - 150, 100], Qt.Orientation.Vertical)
        pet.set_stage(bitpet.Stage(host, lambda: area_of(host), docks.values()))
        host.show()
        after_layout(qapp)  # its floors are read on a later turn
        made.append(host)
        return host, pet, table

    yield make
    for host in made:
        host.close()
        host.deleteLater()
    qapp.processEvents()


def running(pet: bitpet.Pet) -> set[str]:
    names = {pet.ticker: "frames", pet.blinker: "blink", pet.mover: "move", pet.caller: "call", pet.dozer: "doze",
             pet.breather: "breath", pet.asker: "ask"}
    return {name for timer, name in names.items() if timer.isActive()}


def settle(qapp, pet: bitpet.Pet) -> None:
    """The move under way played out (frames stepped by hand, not waited for)."""
    for _ in range(3000):
        if not pet.ticker.isActive():
            return
        pet.step()
    raise AssertionError("still moving")


def screen(host: QWidget, x: int, y: int) -> QPoint:
    return host.mapToGlobal(QPoint(x, y))


def aimed(qapp, pet: bitpet.Pet) -> None:
    """The run planned for the news aimed, as the event loop's next turn does, by hand: no wall clock, and the
    frame timer it starts stopped (frames are stepped by hand)."""
    assert pet.aimer.isActive() and pet.aimer.interval() == turn_ms()
    pet.aimer.stop()
    pet.aim()
    pet.ticker.stop()
    assert pet.planned is None


def after_layout(qapp) -> None:
    """Qt's layout settled and Stage's moved told (its zero timer)."""
    for _ in range(3):
        qapp.processEvents()
        QTest.qWait(turn_ms() + 1)


def turn_ms() -> int:
    """How late a timer of 0 ms comes: 0, or what tests/late_turns.py makes of it."""
    timer = QTimer()
    timer.setInterval(0)
    return timer.interval()


def test_bit_starts_on_the_sessions_floor_drawn_over_the_window_with_no_panel_of_its_own(qapp, stage):
    """Never dropped yet: on the Sessions panel's floor (in its title strip, its feet on the strip's foot), at
    the left end, over everything else in the window; Bit is no panel of the window's."""
    host, pet, _ = stage(home=False)
    bit = pet.stage.bit
    assert bit.isVisible() and bit.parentWidget() is host and bit.geometry() == pet.at
    panel = in_window(host, host.docks["Sessions"])
    assert feet(pet) == floor_of(host, "Sessions") and pet.at.left() == panel.left() and pet.life.on == "dock-sessions"
    assert pet.size() == QSize(0, 0) and pet.parentWidget() is host  # no panel, nothing of it to see
    kids = [kid for kid in host.children() if isinstance(kid, QWidget)]
    assert kids[-5:] == [pet.stage.glow, pet.stage.picture, bit, pet.stage.card, pet.stage.speech]  # over everything else, its words over all


def test_bits_words_are_a_bubble_in_the_ui_font_numbers_and_all(qapp, stage):
    """What Bit says is words, so they are in the window's UI font (not the mono one): a number inside the
    sentence is in the sentence's font."""
    _host, pet, _ = stage()
    speech = pet.stage.speech
    assert look.ui_family() != look.mono_family()  # else the test says nothing
    assert speech.font().family() == look.ui_family() and not speech.font().fixedPitch()
    assert speech.font().pointSizeF() == 9.5
    assert not speech.isVisible()  # nothing said: no bubble
    pet.say("Hi! 2 were open when you shut down.", look.TEXT, 5)
    assert speech.isVisible() and speech.words == "Hi! 2 were open when you shut down."
    pet.hush()
    assert not speech.isVisible() and pet.speech is None


def test_the_floors_are_the_panels_in_sight_and_the_windows_bottom(qapp, stage):
    """A floor for each panel shown in the window: the one behind a tab and a floating one have none (it is a
    window of its own), one closed neither. The window's bottom, over the key bar, all across, always."""
    host, pet, _ = stage()
    docks = host.docks
    area = area_of(host)

    def names() -> list[str]:
        return [ledge.name for ledge in pet.ledges()]

    assert names() == ["dock-sessions", "dock-teams", "dock-preview", bitpet.WINDOW_FLOOR]
    bottom = pet.ledges()[-1]
    assert (bottom.left, bottom.right) == (0.0, (area.width() - bitpet.SPRITE_W) / bitpet.OCTANT)
    assert area.y() + bottom.y * bitpet.OCTANT + bitpet.SPRITE_H == host.statusBar().geometry().top()
    sessions = pet.ledges()[0]
    panel = in_window(host, docks["Sessions"])
    assert area.y() + sessions.y * bitpet.OCTANT + bitpet.SPRITE_H == floor_of(host, "Sessions")
    assert area.x() + sessions.left * bitpet.OCTANT == panel.left()
    assert area.x() + sessions.right * bitpet.OCTANT + bitpet.SPRITE_W == panel.right() + 1
    docks["Team"].raise_()
    after_layout(qapp)
    assert names() == ["dock-team", "dock-teams", "dock-preview", bitpet.WINDOW_FLOOR]
    docks["Sessions"].raise_()
    docks["Preview"].setFloating(True)
    after_layout(qapp)
    assert "dock-preview" not in names()
    docks["Preview"].setFloating(False)
    docks["Preview"].close()
    after_layout(qapp)
    assert "dock-preview" not in names() and names()[-1] == bitpet.WINDOW_FLOOR


def test_a_panel_says_where_its_floor_and_the_room_its_title_strip_leaves_are(qapp, stage):
    """A title strip of its own (design's): the floor where it says ("bitFloor"), Bit's room between "bitLeft" and
    "bitRight" (clear of its title and buttons); room narrower than Bit, no floor there."""
    host, pet, _ = stage()
    dock = host.docks["Preview"]
    panel = in_window(host, dock)
    area = area_of(host)
    dock.setProperty("bitFloor", 52)
    dock.setProperty("bitLeft", 30)
    dock.setProperty("bitRight", 30 + bitpet.SPRITE_W + 40)
    preview = next(ledge for ledge in pet.ledges() if ledge.name == "dock-preview")
    assert area.y() + preview.y * bitpet.OCTANT + bitpet.SPRITE_H == panel.top() + 52
    assert area.x() + preview.left * bitpet.OCTANT == panel.left() + 30
    assert area.x() + preview.right * bitpet.OCTANT + bitpet.SPRITE_W == panel.left() + 30 + bitpet.SPRITE_W + 40
    dock.setProperty("bitRight", 30 + bitpet.SPRITE_W - 1)  # too narrow for Bit's whole picture: a slim floor
    slim = next(ledge for ledge in pet.ledges() if ledge.name == "dock-preview")
    assert slim.slim and area.x() + slim.left * bitpet.OCTANT + bitpet.SLIM_FROM == panel.left() + 30
    assert area.x() + slim.right * bitpet.OCTANT + bitpet.SLIM_TO == panel.left() + 30 + bitpet.SPRITE_W - 1
    dock.setProperty("bitRight", 30 + bitpet.SLIM_TO - bitpet.SLIM_FROM - 1)  # not even the slim moves' room
    assert "dock-preview" not in [ledge.name for ledge in pet.ledges()]
    dock.setProperty("bitRight", True)  # not a number: the whole width
    assert "dock-preview" in [ledge.name for ledge in pet.ledges()]

def test_a_panel_saying_its_floor_or_room_anew_has_the_floors_read_again(qapp, stage):
    """The title strip changes (design's: a count, a button) and rewrites its dock's properties: the stage tells
    Bit's panel to read the floors again; any other property is no news."""
    host, pet, _ = stage()
    dock = host.docks["Preview"]
    heard = []
    pet.stage.moved.connect(lambda: heard.append(1))
    after_layout(qapp)
    heard.clear()
    dock.setProperty("somethingElse", 1)
    after_layout(qapp)
    assert not heard
    for name in ("bitLeft", "bitRight", "bitFloor"):
        dock.setProperty(name, 40)
        after_layout(qapp)
        assert heard, name
        heard.clear()



def test_bit_starts_where_it_was_dropped_last_and_on_its_own_panel_when_that_panel_is_gone(qapp, stage):
    merge_json("config.json", bit_on=["dock-preview", 0.5])
    host, pet, _ = stage()
    panel = in_window(host, host.docks["Preview"])
    assert feet(pet) == floor_of(host, "Preview")
    assert abs(pet.at.left() - (panel.left() + (panel.width() - bitpet.SPRITE_W) / 2)) <= 1
    merge_json("config.json", bit_on=["dock-gone", 0.5])
    _, pet, _ = stage()
    assert pet.life.on == "dock-sessions"  # home: the Sessions panel's floor


def test_the_frame_timer_is_a_precise_one_and_still_only_single_shot_timers_run(qapp, stage):
    """No frame timer while nothing moves: the next blink, move and doze wait as single shots. While it moves, a
    precise timer (a coarse one rounds to 15.6 ms on Windows)."""
    _, pet, _ = stage()
    assert pet.ticker.timerType() == Qt.TimerType.PreciseTimer and pet.ticker.interval() == bitpet.FRAME_MS
    settle(qapp, pet)
    assert running(pet) == {"blink", "move", "doze"}
    assert all(timer.isSingleShot() for timer in (pet.blinker, pet.mover, pet.dozer))
    pet.blink()
    assert "frames" in running(pet)  # a blink: a few frames...
    settle(qapp, pet)
    assert "frames" not in running(pet)  # ...and still again


def test_with_no_window_to_live_on_nothing_runs(qapp):
    pet = bitpet.Pet(look.ACCENT, seed=3)
    pet.show()
    try:
        qapp.processEvents()
        pet.set_mood(0, 1)
        assert not pet.lively() and running(pet) == set() and pet.at.isNull()
    finally:
        pet.close()
        pet.deleteLater()


def test_out_of_sight_nothing_runs_and_a_panel_closed_is_no_end_of_bit(qapp, stage):
    """The window minimised: every timer stops; back in sight, they wait again. A panel closed (any one: Bit has
    none of its own) leaves Bit on the window, on the floor under it."""
    host, pet, _ = stage()
    settle(qapp, pet)
    host.docks["Teams"].close()
    after_layout(qapp)
    settle(qapp, pet)
    assert pet.stage.bit.isVisible() and not pet.at.isNull() and pet.life.on != "dock-teams"
    assert running(pet) == {"blink", "move", "doze"}
    host.setWindowState(Qt.WindowState.WindowMinimized)
    qapp.processEvents()
    assert running(pet) == set()
    host.setWindowState(Qt.WindowState.WindowNoState)
    qapp.processEvents()
    assert running(pet) == {"blink", "move", "doze"}


def test_strolls_on_the_window_go_along_its_floors_and_never_rest_over_a_panels_content(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    floors = {floor_of(host, name) for name in ("Sessions", "Teams", "Preview")}
    floors.add(host.statusBar().geometry().top())
    places = set()
    for _ in range(60):
        pet.stroll()
        settle(qapp, pet)
        assert feet(pet) in floors
        places.add(pet.at.x() // 50)
    assert len(places) >= 3


def test_a_session_needing_you_brings_a_call_and_a_call_again_till_none_does(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    pet.set_mood(0, 1)
    assert pet.life.action == "call" and "frames" in running(pet)
    settle(qapp, pet)
    assert running(pet) == {"blink", "call"}  # the next call waits; no stroll, no doze while you are needed
    pet.set_mood(0, 0)
    settle(qapp, pet)
    assert running(pet) == {"blink", "move", "doze"}


def test_away_draws_no_bit_and_its_words_stay(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.say("hello", look.TEXT)
    pet.set_way("away")
    speech = pet.stage.speech
    assert pet.at.isNull() and not pet.stage.bit.isVisible() and running(pet) == set()
    assert speech.isVisible() and speech.words == "hello"  # in the window's bottom corner, where Bit would stand
    assert speech.geometry().bottom() < area_of(host).bottom() and speech.geometry().left() >= 0
    pet.set_mood(0, 1)  # no call: nothing to show it
    assert running(pet) == set()
    pet.set_way("pixels")
    assert not pet.at.isNull() and pet.stage.bit.isVisible()


def test_no_motion_holds_a_pose_for_the_news_and_runs_no_timer(qapp, stage):
    """View ▸ Reduce motion: off. A session needing you: a still call (arms up, eyes wide); none: standing."""
    _, pet, _ = stage()
    settle(qapp, pet)
    standing = pet.shown
    pet.set_motion("off")
    assert running(pet) == set() and pet.shown == standing
    pet.set_mood(0, 1)
    assert running(pet) == set() and pet.shown != standing and pet.life.beat == bitpet.CALL_HELD
    pet.set_mood(0, 0)
    assert running(pet) == set() and pet.shown == standing
    QTest.mouseClick(pet.stage.bit, Qt.MouseButton.LeftButton, pos=pet.stage.bit.rect().center())
    assert running(pet) == set() and pet.life.resting()  # a click: no hop either


def own_pixel(bit: QWidget) -> QPoint:
    mask = bit.mask()
    return next(QPoint(x, y) for y in range(bit.height()) for x in range(bit.width()) if mask.contains(QPoint(x, y)))


def test_bit_takes_a_click_only_on_its_own_pixels_never_on_the_picture_it_carries(qapp, stage):
    """On the window's bottom over the Preview, a click beside Bit's pixels (in its picture's box) goes to the
    panel under it; one on them hops Bit. The card's picture it carries never takes one."""
    host, pet, _ = stage()
    assert pet.life.put_on(bitpet.WINDOW_FLOOR, 1.0)
    pet.draw()
    settle(qapp, pet)
    preview = host.preview
    bit = pet.stage.bit
    beside = QPoint(0, bit.height() - 1)
    assert not bit.mask().contains(beside) and in_window(host, preview).contains(bit.mapTo(host, beside))
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, beside))
    assert preview.clicks == 1 and pet.life.resting()  # through to what lies under it
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, own_pixel(bit)))
    assert preview.clicks == 1 and pet.life.action == "jump"
    assert pet.stage.card.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_dragged_bit_goes_with_the_mouse_and_let_go_falls_onto_the_floor_under_it(qapp, stage):
    """Pressed on its pixels and moved past the drag distance: Bit lifted (no click), its place under the mouse as
    it was taken, never out of its area; let go over the Sessions list, it falls (faster and faster) onto the
    floor under it, Bit's panel's, kept with how far along (config.json "bit_on"); a session needing you
    meanwhile: its call waits till it is down."""
    host, pet, table = stage()
    settle(qapp, pet)
    bit, area = pet.stage.bit, area_of(host)
    own = own_pixel(bit)
    taken = bit.mapTo(host, own)
    handle = host.windowHandle()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=taken)
    QTest.mouseMove(handle, taken + QPoint(1, 0))  # not yet a drag
    assert not pet.dragging and pet.life.resting()
    QTest.mouseMove(handle, taken + QPoint(150, -120))
    assert pet.dragging and pet.life.action == "held" and running(pet) <= {"frames"}
    assert pet.at.topLeft() == taken + QPoint(150, -120) - own  # where the mouse has it
    pet.set_mood(0, 1)
    assert pet.life.action == "held"  # no call in the hand
    QTest.mouseMove(handle, QPoint(-500, -500))  # past the area's top left: held in it
    assert pet.at.topLeft() == area.topLeft()
    sessions = in_window(host, table)
    over = QPoint(sessions.center().x(), sessions.top() + 60)
    QTest.mouseMove(handle, over)
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=over)
    assert not pet.dragging and pet.hand is None and table.clicks == 0
    assert pet.life.action == "fall" and pet.life.fall_to == "dock-teams"
    panel = in_window(host, host.docks["Teams"])
    x = over.x() - own.x()
    saved = read_json("config.json")["bit_on"]
    assert saved == ["dock-teams", round((x - panel.left()) / (panel.width() - bitpet.SPRITE_W), 4)]
    drops = []
    while pet.life.action == "fall":
        was = pet.at.top()
        pet.step()
        pet.ticker.stop()
        drops.append(pet.at.top() - was)
    assert max(drops) > drops[0] and feet(pet) == floor_of(host, "Teams") and pet.at.left() == x
    pet.go()
    settle(qapp, pet)
    assert "call" in running(pet)  # down: its call comes


def test_a_press_without_a_drag_is_a_click(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    bit = pet.stage.bit
    at = bit.mapTo(host, own_pixel(bit))
    QTest.mousePress(host.windowHandle(), Qt.MouseButton.LeftButton, pos=at)
    assert pet.life.resting()  # nothing yet: it may be a drag
    QTest.mouseRelease(host.windowHandle(), Qt.MouseButton.LeftButton, pos=at)
    assert pet.life.action == "jump" and read_json("config.json")["bit_on"] == ["dock-teams", 0.0]  # no new place


def test_with_motion_off_bit_can_still_be_dragged_and_is_on_its_floor_at_once(qapp, stage):
    host, pet, _ = stage()
    pet.set_motion("off")
    bit = pet.stage.bit
    at = bit.mapTo(host, own_pixel(bit))
    to = in_window(host, host.preview).center()
    QTest.mousePress(host.windowHandle(), Qt.MouseButton.LeftButton, pos=at)
    QTest.mouseMove(host.windowHandle(), to)
    QTest.mouseRelease(host.windowHandle(), Qt.MouseButton.LeftButton, pos=to)
    assert bit.geometry().topLeft() == pet.at.topLeft() and feet(pet) == host.statusBar().geometry().top()
    assert running(pet) == set() and pet.life.resting()
    assert read_json("config.json")["bit_on"][0] == bitpet.WINDOW_FLOOR


def lift(host, pet):
    """Bit taken and moved past the drag distance; the mouse handle and the point it was taken at."""
    bit = pet.stage.bit
    own = own_pixel(bit)
    taken = bit.mapTo(host, own)
    handle = host.windowHandle()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=taken)
    QTest.mouseMove(handle, taken + QPoint(30, 30))
    assert pet.dragging
    return handle, own


def hold(host, own: QPoint, x: int, floor: int) -> QPoint:
    """Where the mouse is for Bit, taken by its pixel own, to be held just over a floor whose feet line is at floor
    (Bit's top a few pixels above where it would stand), its picture's middle at x."""
    return QPoint(x - bitpet.SPRITE_W // 2 + own.x(), floor - bitpet.SPRITE_H + own.y() - 8)


def test_while_bit_is_held_every_floor_it_can_stand_on_is_lit_and_the_one_under_it_is_the_target(qapp, stage):
    """Lifted: a light on each panel head in sight and the window's bottom (the floors Bit has), the one it would
    land on named and aimed at the line its feet go on, Bit's picture wide, kept in step with every move; the
    target is the floor release drops it onto."""
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.set_motion("off")
    glow = pet.stage.glow
    assert not glow.isVisible() and glow.lights == ()  # nothing while it is not in the hand
    handle, own = lift(host, pet)
    names = {ledge.name for ledge in pet.life.ledges}
    assert glow.isVisible() and glow.level == 1.0 and glow.geometry() == host.rect()
    assert {light.name for light in glow.lights} == names | {bitpet.WINDOW_FLOOR} and "dock-teams" in names
    area = area_of(host)
    window = next(light for light in glow.lights if light.name == bitpet.WINDOW_FLOOR)
    assert window.feet == area.bottom() + 1 and window.strip.isNull()
    for name in ("Teams", "Preview"):
        light = next(light for light in glow.lights if light.name == f"dock-{name.lower()}")
        panel = in_window(host, host.docks[name])
        assert light.feet == floor_of(host, name) and light.strip.top() == panel.top()  # the head, down to the feet line
        assert light.strip.bottom() + 1 == light.feet
    spots = {"dock-teams": hold(host, own, in_window(host, host.docks["Teams"]).center().x(), floor_of(host, "Teams")),
             bitpet.WINDOW_FLOOR: hold(host, own, area.center().x(), area.bottom() + 1)}
    for name, spot in spots.items():
        QTest.mouseMove(handle, spot)
        assert glow.target == name == pet.life.under(pet.life.x, pet.life.y).name, name
        landed = glow.landing
        assert landed.width() == bitpet.SPRITE_W and landed.height() == 1
        assert abs(landed.left() - (spot.x() - own.x())) <= bitpet.OCTANT  # where it would stand: under the hand
    QTest.mouseMove(handle, QPoint(-500, -500))
    assert glow.target and glow.isVisible()  # held in the area: a floor still the one under it
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=QPoint(-500, -500))


def test_a_panel_with_no_room_for_bit_is_not_lit(qapp, stage):
    """Only the floors Bit can stand on are lit: a head too narrow for it has no light."""
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.set_motion("off")
    host.docks["Preview"].setProperty("bitLeft", 20)
    host.docks["Preview"].setProperty("bitRight", 20 + bitpet.SLIM_TO - bitpet.SLIM_FROM - 1)
    lift(host, pet)
    names = {light.name for light in pet.stage.glow.lights}
    assert "dock-preview" not in names and {"dock-teams", bitpet.WINDOW_FLOOR} <= names


def test_the_light_goes_out_when_bit_is_let_go_at_once_with_motion_off_and_by_a_fade_otherwise(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    for motion in ("off", "calm", "full"):
        pet.set_motion(motion)
        glow = pet.stage.glow
        handle, _ = lift(host, pet)
        assert glow.isVisible()
        if motion != "off":
            assert glow.fader.duration() == {"calm": 280, "full": 160}[motion]  # fading in: calm slower
        over = in_window(host, host.docks["Teams"]).center()
        QTest.mouseMove(handle, over)
        QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=over)
        if motion == "off":
            assert not glow.isVisible() and glow.level == 0.0 and glow.lights == ()
        else:
            assert glow.isVisible() and glow.fader.endValue() == 0.0 and glow.fader.state() == glow.fader.State.Running
            for _ in range(200):
                if not glow.isVisible():
                    break
                QTest.qWait(10)
            assert not glow.isVisible() and glow.level == 0.0 and glow.lights == () and glow.target == ""
        settle(qapp, pet)


def test_the_light_costs_nothing_when_bit_is_not_in_the_hand(qapp, stage):
    _host, pet, _ = stage()
    settle(qapp, pet)
    glow = pet.stage.glow
    pet.set_motion("full")
    assert not glow.isVisible() and glow.fader.state() == glow.fader.State.Stopped
    pet.aim_floors()  # no hand: nothing aimed, nothing shown
    assert glow.target == "" and not glow.isVisible()
    glow.dim(100)  # dimming what is not lit starts nothing
    assert glow.fader.state() == glow.fader.State.Stopped
    assert glow.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # never takes a click


def test_bit_hidden_while_held_puts_the_light_out(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.set_motion("calm")
    lift(host, pet)
    glow = pet.stage.glow
    assert glow.isVisible()
    pet.hide()
    assert not glow.isVisible() and glow.lights == () and glow.fader.state() == glow.fader.State.Stopped


def test_the_light_is_under_bit_and_over_the_panels_and_drawn_in_the_accent_on_the_target_only(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.set_motion("off")
    handle, own = lift(host, pet)
    kids = [kid for kid in host.children() if isinstance(kid, QWidget)]
    assert kids[-5:] == [pet.stage.glow, pet.stage.picture, pet.stage.bit, pet.stage.card, pet.stage.speech]
    teams = in_window(host, host.docks["Teams"])
    over = hold(host, own, teams.center().x(), floor_of(host, "Teams"))
    QTest.mouseMove(handle, over)
    image = host.grab().toImage()
    light = next(light for light in pet.stage.glow.lights if light.name == "dock-teams")
    other = next(light for light in pet.stage.glow.lights if light.name == "dock-preview")
    accent = QColor(*pet.accent)

    def warmth(point: QPoint) -> int:
        colour = image.pixelColor(point)
        return colour.red() - colour.blue()

    target_head = QPoint(light.strip.right() - 120, light.strip.top() + 6)
    other_head = QPoint(other.strip.right() - 120, other.strip.top() + 6)
    assert warmth(target_head) > warmth(other_head)  # the accent washes the target's head and not the others
    assert accent.red() > accent.blue()
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=over)


def test_a_window_resized_keeps_bit_on_its_floor_as_far_along_it(qapp, stage):
    merge_json("config.json", bit_on=["dock-preview", 0.5])
    host, pet, _ = stage()
    settle(qapp, pet)
    host.resize(1200, 640)
    after_layout(qapp)
    panel = in_window(host, host.docks["Preview"])
    assert feet(pet) == floor_of(host, "Preview")
    assert abs(pet.at.left() - (panel.left() + (panel.width() - bitpet.SPRITE_W) / 2)) <= 1


def test_its_panel_closed_under_it_bit_falls_onto_the_floor_under_it(qapp, stage):
    """Preview closed under Bit: it falls onto the nearest floor under it, wherever the platform's layout puts
    one: the Sessions panel that fills the room Preview left when its head is as high as Preview's was (a
    title bar's height follows the style and the font), else the window's bottom. Worked out from the floors'
    geometry, never a layout assumed."""
    merge_json("config.json", bit_on=["dock-preview", 0.5])
    host, pet, _ = stage()
    settle(qapp, pet)
    life = pet.life
    x, y = life.x, life.y
    assert life.on == "dock-preview"
    host.docks["Preview"].close()
    for _ in range(3000):  # the move told on a later turn: seen as the fall begins, before its frames play it out
        if life.action == "fall":
            break
        qapp.processEvents()
        QTest.qWait(1)
    reach = bitpet.SPRITE_W / 2 / bitpet.OCTANT
    under = [ledge for ledge in life.ledges
             if ledge.left - reach <= x <= ledge.right + reach and ledge.y >= y - 1e-6]
    assert under and "dock-preview" not in {ledge.name for ledge in life.ledges}  # at least the window's bottom
    nearest = min(under, key=lambda ledge: ledge.y)
    # the nearest floor once the layout has settled, or the window's bottom: where the fall is aimed is chosen at
    # the first move told, which may come before Sessions has grown into Preview's room (timing, per platform)
    assert life.action == "fall" and life.fall_to in {nearest.name, bitpet.WINDOW_FLOOR}
    settle(qapp, pet)
    assert life.resting() and life.on in {nearest.name, bitpet.WINDOW_FLOOR}
    if life.on == bitpet.WINDOW_FLOOR:
        assert feet(pet) == host.statusBar().geometry().top()
    else:
        panel = next(dock for dock in host.docks.values() if dock.objectName() == life.on)
        assert feet(pet) == in_window(host, panel.widget()).top()


def place(host: QWidget, x: int, y: int, w: int = 300, h: int = 24) -> QRect:
    """A card or row on the screen, at x, y in the window."""
    return QRect(screen(host, x, y), QSize(w, h))


def play_till(pet: bitpet.Pet, *actions: str, most: int = 3000) -> list[str]:
    seen = []
    for _ in range(most):
        if pet.life.action in actions:
            return seen
        pet.step()
        pet.ticker.stop()
        if not seen or seen[-1] != pet.life.action:
            seen.append(pet.life.action)
    raise AssertionError(f"never {actions}: {pet.life.action}")


def row_in(host: QMainWindow, down: int = 100, w: int = 300) -> tuple[QRect, QRect]:
    """A row in the Sessions list, on the screen; and the list, in the window."""
    sessions = in_window(host, host.docks["Sessions"].widget())
    return place(host, sessions.left() + 20, sessions.top() + down, w), sessions


def test_needing_you_bit_goes_to_its_panels_floor_over_the_row_and_calls_there(qapp, stage):
    """From its own panel under the list: a hop up onto the Sessions panel's floor, along it to over the row (its
    right side EDGE in from the row's right end), and a call there; it stays."""
    host, pet, _ = stage()
    settle(qapp, pet)
    row, sessions = row_in(host)
    pet.needs_you(lambda: row)
    assert pet.life.planned and pet.life.resting()  # aimed on the next turn
    pet.set_mood(0, 1)
    assert pet.life.resting()  # planned: no call where it stands first
    aimed(qapp, pet)
    assert pet.life.then == "call"
    seen = play_till(pet, "call")
    assert "hop" in seen
    bit = pet.stage.bit.geometry()
    assert feet(pet) == floor_of(host, "Sessions") and bit.right() + 1 == sessions.left() + 20 + 300 - bitpet.EDGE
    for _ in range(bitpet.CALL_FOR + 5):
        pet.step()
        pet.ticker.stop()
    assert pet.stage.bit.geometry() == bit  # it stays there


def test_a_row_past_its_panels_floor_or_out_of_sight(qapp, stage):
    """A row whose right end is past the floor's: Bit at the floor's end. A place out of Bit's area, or none (out
    of sight): a call where Bit stands."""
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.set_mood(0, 1)
    settle(qapp, pet)
    sessions = in_window(host, host.docks["Sessions"])
    row, _ = row_in(host, w=5000)
    pet.needs_you(lambda: row)
    aimed(qapp, pet)
    play_till(pet, "call")
    assert pet.at.right() == sessions.right() and feet(pet) == floor_of(host, "Sessions")
    at = pet.at
    for where in (lambda: place(host, 100, 5), lambda: None):
        pet.life.rest()
        pet.needs_you(where)
        aimed(qapp, pet)
        assert pet.life.action == "call" and pet.life.goal is None and pet.at == at


def test_done_with_a_card_gone_to_another_lane_the_picture_comes_up_into_bits_hands_and_goes_down_at_its_new_place(
        qapp, stage):
    """Both on the Sessions panel's floor: over where the card was, its picture up into Bit's hands; carried to
    over where it is now, and down there; a cheer."""
    host, pet, _ = stage()
    settle(qapp, pet)
    sessions = in_window(host, host.docks["Sessions"].widget())
    card = QPixmap(120, 60)
    card.fill(QColor("#2e8b57"))
    old = place(host, sessions.left() + 250, sessions.top() + 80, 120)
    new = place(host, sessions.left() + 30, sessions.top() + 200, 120)
    pet.done(old, card, lambda: new)
    aimed(qapp, pet)
    shown, seen, painted = pet.stage.card, [], None
    floor = floor_of(host, "Sessions")
    for _ in range(3000):
        pet.step()
        pet.ticker.stop()
        geometry = pet.stage.bit.geometry()
        seen.append((pet.life.action, (geometry.right() + 1, geometry.bottom() + 1),
                     shown.geometry() if shown.isVisible() else None, shown.clear))
        if pet.life.action == "carry" and painted is None:
            painted = host.grab().toImage().pixelColor(shown.geometry().center()).name()
        if pet.life.action in bitmoves.CHEERS:
            break
    catch = [(spot, clear) for action, _, spot, clear in seen if action == "catch"]
    there = sessions.left() + 250 + 120 - bitpet.EDGE
    assert catch and all(at == (there, floor) for action, at, *_ in seen if action == "catch")
    assert catch[0][0].top() > catch[-1][0].top() and catch[0][1] < catch[-1][1] == 1.0  # up into its hands
    assert any(action == "carry" for action, *_ in seen) and painted == "#2e8b57"  # in front of Bit
    drop = [(spot, clear) for action, _, spot, clear in seen if action == "drop"]
    back = sessions.left() + 30 + 120 - bitpet.EDGE
    drops = [at for action, at, *_ in seen if action == "drop"]
    assert drops and all(at == (back, floor) for at in drops)
    assert drop[0][0].top() < drop[-1][0].top() and drop[0][1] > drop[-1][1]  # down at its new place
    assert pet.carried is None and not shown.isVisible()
    assert all(spot is None or host.childAt(spot.center()) is not shown for _, _, spot, _ in seen)


def test_done_with_no_card_to_carry_bit_walks_to_it_and_cheers_and_out_of_sight_cheers_where_it_stands(qapp, stage):
    """The Table (no card's picture), a card that stayed in its lane, or where it was not in sight: Bit goes to
    over where the session is now and cheers. Nowhere in sight: a cheer in place."""
    host, pet, _ = stage()
    settle(qapp, pet)
    card = QPixmap(200, 80)
    row, sessions = row_in(host, w=200)
    nearly, _ = row_in(host, down=101, w=200)
    for at, picture in ((None, None), (row_in(host, down=150, w=100)[0], None),  # the Table: where it was, no card
                        (row, card), (nearly.translated(1, 0), card)):
        pet.life.rest()
        assert pet.life.put_on("dock-teams", 0.0)  # off where it goes
        pet.done(at, picture, lambda: row)
        aimed(qapp, pet)
        assert pet.carried is None and pet.life.then == "cheer" and pet.life.goal is not None
        play_till(pet, *bitmoves.CHEERS)
        assert feet(pet) == floor_of(host, "Sessions") and pet.at.right() + 1 == sessions.left() + 220 - bitpet.EDGE
    at = pet.at
    pet.life.rest()
    pet.done(None, None, lambda: None)
    aimed(qapp, pet)
    assert pet.life.action in bitmoves.CHEERS and pet.life.goal is None and pet.at == at


def test_the_news_out_of_sight_away_still_or_in_the_hand_plans_no_run(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    row, _ = row_in(host)

    def told() -> bool:
        pet.needs_you(lambda: row)
        return pet.planned is not None

    pet.set_motion("off")
    assert not told()
    pet.set_motion("full")
    pet.set_way("away")
    assert not told()
    pet.set_way("pixels")
    pet.hide()
    assert not told()
    pet.show()
    qapp.processEvents()
    pet.dragging = True
    assert not told()
    pet.dragging = False
    assert told()


def test_a_panel_raised_brings_its_tab_to_the_front_and_only_then_is_bit_raised_over_it(qapp):
    """Stage says moved after Qt's own handling: a panel raised from behind a tab first finds itself on top (its
    tab to the front), then Bit, drawn on moved, is raised over it again; drawn at once, Bit would be on top
    instead and the panel would stay behind its tab."""
    host = QMainWindow()
    host.setCentralWidget(QWidget())
    docks = []
    for name in ("Sessions", "Team"):
        dock = QDockWidget(name, host)
        dock.setObjectName(name)
        dock.setWidget(QWidget())
        host.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
        docks.append(dock)
    sessions, team = docks
    host.tabifyDockWidget(sessions, team)
    stage = bitpet.Stage(host, host.rect, docks)
    picture = QPixmap(bitpet.SPRITE_W, bitpet.SPRITE_H)
    picture.fill(QColor("#2e8b57"))

    def draw() -> None:
        stage.show(QRect(QPoint(10, 40), picture.size()), picture, ("still",), QRegion(picture.rect()), None, None)

    stage.moved.connect(draw)
    host.resize(500, 400)
    host.show()
    try:
        after_layout(qapp)
        team.raise_()
        after_layout(qapp)
        seen: list[bool] = []
        sessions.visibilityChanged.connect(seen.append)
        sessions.raise_()
        after_layout(qapp)
        assert seen[-1:] == [True]  # its tab to the front
        assert [kid for kid in host.children() if isinstance(kid, QWidget)][-5:] == [
            stage.glow, stage.picture, stage.bit, stage.card, stage.speech]
        moved = []
        stage.moved.connect(lambda: moved.append(1))
        host.resize(600, 450)  # the window resized: drawn again, once the layout settled
        after_layout(qapp)
        assert moved
    finally:
        host.close()
        host.deleteLater()
        qapp.processEvents()


# --- a panel too narrow for all of Bit: a slim floor --------------------------------------------------------

# A panel's title strip leaving 54 px (a rail head's room) beside a wide one and the window's bottom: a slim
# floor's span is for Bit's top left, so that the columns the slim moves draw on (SLIM_FROM..SLIM_TO) are in the room.
SLIM_LEFT = (0.0 - bitpet.SLIM_FROM) / bitpet.OCTANT
SLIM_RIGHT = (54.0 - bitpet.SLIM_TO) / bitpet.OCTANT
S = bitpet.Ledge("s", 30.0, SLIM_LEFT, SLIM_RIGHT, True)
WIDE_ABOVE = bitpet.Ledge("w", 10.0, 40.0, 100.0)
SLIM_FLOORS = (S, WIDE_ABOVE, BOTTOM)
_columns: dict = {}


def drawn(frame) -> tuple[int, int]:
    """The first and last column of its box Bit itself is drawn on (its light and its Z's go a little further). Its own
    pixels have one round them, to be caught more easily: that one is taken off."""
    if frame.pose not in _columns:
        own = bitfine.Sprite(frame.pose, 1.0).own.boundingRect().translated(-bitfine.OVER[0], 0)
        _columns[frame.pose] = (own.left() + 1, own.right() - 1)
    return _columns[frame.pose]


def test_the_slim_moves_are_the_ones_that_stay_in_their_columns(qapp):
    """What the slim floors rest on: every move in SLIM draws only in SLIM_FROM to SLIM_TO (measured at points of
    every move, both ways, every call and eyes), and the ones left out are those that reach out of them."""
    inside, outside = set(), set()
    for action in bitmoves.TRAITS:
        for direction, call, eyes, beat in itertools.product((1, -1), bitmoves.CALLS, ("normal", "alarm", "sleep"),
                                                            (0, 5, 12, 25, 47, 80)):
            context = bitmoves.Context(beat=beat, frame=beat * 2, direction=direction, distance=beat * 1.2,
                                       gait=beat / 7, eyes=eyes, call=call, working=True)
            made = bitmoves.frame(action, context)
            first, last = drawn(bitart.Frame(bitart.themed(made.pose, (217, 119, 87)), made.effects))
            (inside if bitpet.SLIM_FROM <= first and last < bitpet.SLIM_TO else outside).add(action)
    assert not (bitpet.SLIM & outside), bitpet.SLIM & outside  # none of the slim moves reaches out
    assert outside - bitpet.SLIM >= {"call", "alarm", "cheer", "dance", "yawn", "wake", "jump"}


def test_on_a_slim_floor_bit_never_draws_outside_its_room_whatever_happens_to_it(qapp):
    """Moves, clicks, a doze and a start from it, work to do: every frame it stands on the slim floor, its picture
    is inside the room (a blend out of a wide pose included)."""
    stood = 0
    for seed in range(4):
        bit = on(S, S.left + 2.0, seed=seed, floors=SLIM_FLOORS)
        rng = random.Random(seed)
        now = 0.0
        for frame in range(1500):
            if bit.resting() and rng.random() < 0.1:
                what = rng.choice(("move", "click", "doze", "rouse", "work"))
                now += 2.0
                if what == "move":
                    bit.next_move(WIDE, HIGH)
                elif what == "click":
                    bit.click(now)
                elif what == "doze":
                    bit.doze()
                elif what == "rouse":
                    bit.rouse()
                else:
                    bit.set_mood(1, 0)
            bit.advance(WIDE, HIGH)
            first, last = drawn(bit.picture(ACCENT))
            if bit.on == "s" and bit.action not in bitpet.AIR:
                stood += 1
                assert bitpet.SLIM_FROM <= first and last < bitpet.SLIM_TO, (seed, frame, bit.action, first, last)
    assert stood > 3000  # it stood there for most of it


def test_a_call_or_a_cheer_on_a_slim_floor_goes_to_a_floor_with_room_first(qapp):
    """No room for arms up: it hops from where it stands onto the nearest floor with room, and calls (or cheers)
    there; what it does on the slim floor stays slim."""
    for how in ("call", "cheer"):
        bit = on(S, S.left + 2.0, floors=SLIM_FLOORS)
        if how == "call":
            bit.set_mood(0, 1)
        else:
            bit.cheer()
        assert bit.action == "hop" and bit.then == how  # no call standing there
        for _ in range(600):
            bit.advance(WIDE, HIGH)
            if bit.action == how:
                break
        assert bit.action == how and bit.on in ("w", bitpet.WINDOW_FLOOR), how
        assert not next(ledge for ledge in SLIM_FLOORS if ledge.name == bit.on).slim
    quiet = on(S, S.left + 2.0, floors=SLIM_FLOORS)
    quiet.click(1.0)  # a click: an eyes-wide look and a bounce on the spot, no arms out
    assert quiet.on == "s" and quiet.action in bitpet.SLIM_OK
    quiet.doze()
    assert quiet.action == "nod"  # no yawn with its arms out: it nods off
    only = on(S, S.left + 2.0, floors=(S,))  # no floor with room at all: it stays and does what fits
    only.set_mood(0, 1)
    assert only.on == "s" and only.action in bitpet.SLIM_OK


def test_a_floor_is_slim_by_the_room_its_panel_leaves_and_a_drop_reaches_every_head(qapp, stage):
    """Measured from each panel's room, never from which panel it is: wide enough for the picture, a floor for
    every move; narrower but wide enough for the slim moves, a slim floor; narrower, none. Let go over any
    floor's span a little above it, Bit falls onto that floor."""
    host, pet, _ = stage()
    dock = host.docks["Preview"]
    dock.setProperty("bitLeft", 20)
    for room, slim in ((bitpet.SPRITE_W, False), (bitpet.SPRITE_W - 1, True), (bitpet.SLIM_TO - bitpet.SLIM_FROM, True)):
        dock.setProperty("bitRight", 20 + room)
        found = next(ledge for ledge in pet.ledges() if ledge.name == "dock-preview")
        assert found.slim is slim, room
    dock.setProperty("bitRight", 20 + bitpet.SLIM_TO - bitpet.SLIM_FROM - 1)
    assert "dock-preview" not in [ledge.name for ledge in pet.ledges()]
    dock.setProperty("bitRight", 20 + 54)  # a rail head's room: a slim floor
    life = pet.life
    life.set_ledges(pet.ledges())
    assert [ledge.name for ledge in life.ledges if ledge.slim] == ["dock-preview"]
    for ledge in life.ledges:
        for along in (0.0, 0.5, 1.0):
            at = life.under(ledge.at(along), ledge.y - 6.0)
            assert at is not None and at.name == ledge.name, (ledge.name, along, at and at.name)


def test_bits_words_are_a_bubble_over_it_or_under_it_with_no_room_above_never_taking_a_click(qapp, stage):
    host, pet, _ = stage()
    speech = pet.stage.speech
    assert speech.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    pet.life.put_on("dock-teams", 0.5)
    pet.draw()
    pet.say("Hello there", look.TEXT)
    at, said = pet.at, speech.stands  # but for its tail, which goes on to its face
    assert said.bottom() < at.top() and said.top() >= 0  # over it
    assert abs(said.center().x() - at.center().x()) <= 2 or said.left() == bitspeech.BUBBLE_EDGE
    pet.life.put_on("dock-sessions", 0.0)
    host.menuWidget().setFixedHeight(4)  # no room above it in the window
    after_layout(qapp)
    pet.life.put_on("dock-sessions", 0.0)
    pet.draw()
    assert speech.below and speech.stands.top() > pet.at.bottom() - 2
    pet.say("A very long word " * 30, look.AMBER)  # wraps, and stays inside the window
    assert speech.stands.width() <= bitspeech.BUBBLE_MOST and speech.geometry().right() < host.width()
    pet.hush()
    assert not speech.isVisible()
    pet.say("for a moment", look.TEXT, 0.01)
    QTest.qWait(80)
    assert not speech.isVisible() and pet.speech is None  # its time is up


def test_clicking_bit_asks_what_it_said_last(qapp, stage):
    host, pet, _ = stage()
    heard = []
    pet.asked.connect(lambda: heard.append(1))
    bit = pet.stage.bit
    at = bit.mapTo(host, own_pixel(bit))
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=at)
    assert heard == [1]


def test_bit_v2_walk_turns_three_quarters_and_landing_squashes_with_dust():
    bit = on(B, 80.0)
    bit.start("walk", 40)
    bit.heading = (1.0, 0.0)
    bit.direction = 1
    for _ in range(4):
        bit.advance(WIDE, HIGH)
    walk_pose = bit.picture(ACCENT).pose
    assert 18 <= walk_pose.turn <= 30  # smoothly pivoted 3/4 toward travel direction

    dropped = drop_from(80.0, 20.0)
    while dropped.action == "fall":
        dropped.advance(WIDE, HIGH)
    assert dropped.land_bounce == bitpet.LAND_FRAMES and dropped.moving()
    impact = dropped.picture(ACCENT)
    assert impact.pose.squash < 0.95 and any(e.kind == "dust" for e in impact.effects)
    live_out(dropped)
    assert dropped.land_bounce == 0 and not dropped.moving()


def test_bit_v2_drag_pendulum_swings_and_its_look_at_the_pointer_costs_nothing_once_there(qapp, stage):
    bit = on(B, 80.0)
    bit.lift()
    bit.pull(6.0)
    bit.pull(6.0)
    for _ in range(3):
        bit.advance(WIDE, HIGH)
    swung = bit.picture(ACCENT).pose
    assert abs(swung.lean) > 0 and abs(swung.tilt) > 0
    for _ in range(40):
        bit.advance(WIDE, HIGH)
    assert bit.drag_swing == 0.0  # settles when drag stops

    host, pet, _ = stage()
    settle(qapp, pet)
    assert "frames" not in running(pet)
    # Whole-window 2D gaze: point far to the right and below Bit's head
    far = host.mapToGlobal(QPoint(pet.at.center().x() + 260, pet.at.top() + 180))
    pet.look_at(far)
    assert pet.life.gaze[0] > 0.5 and pet.life.gaze[1] > 0.5 and "frames" in running(pet)  # its head goes there
    settle(qapp, pet)
    assert "frames" not in running(pet)
    gazing = pet.life.picture(ACCENT).pose
    assert gazing.tilt > 0 and gazing.turn > 0 and gazing.look[0] > 0 and gazing.look[1] > 0
    pet.unhover()
    assert pet.life.gaze == (0.0, 0.0)


def test_bit_jetpack_fires_on_cross_panel_flight_and_lands_with_squash(qapp, stage):
    for style in bitpet.JET_STYLES:
        bit = on(C, 90.0)
        bit.hop_to((10.0, A.y), A.name, style=style)
        assert bit.action == "hop" and bit.jetpack is True and bit.jet_style == style
        assert bit.hop_for >= bitpet.JET_FRAMES[0]
        state = bit.jetpack_state()
        assert state is not None and state[0] > 0
        pm = bitpet.sprite(bit.picture(ACCENT), jetpack=state)
        assert pm.devicePixelRatio() == float(bitpet.RENDER_SCALE)
        for _ in range(160):
            bit.advance(WIDE, HIGH)
            bit.picture(ACCENT)
            if bit.action != "hop":
                break
        assert bit.on == A.name and bit.jetpack is False and bit.land_bounce > 0

    # World-space smoke/spark puffs appear during flight and clear cleanly when finished
    _host, pet, _ = stage()
    settle(qapp, pet)
    pet.life.hop_to((pet.life.x + 60.0, pet.life.y), pet.life.on or bitpet.WINDOW_FLOOR, jetpack=True, style="swoop")
    for _ in range(8):
        pet.step()
    assert pet.stage.glow.puffs and pet.stage.glow.isVisible()
    settle(qapp, pet)
    assert not pet.stage.glow.puffs and not pet.stage.glow.isVisible() and "frames" not in running(pet)

    calm = on(C, 90.0)
    calm.calm = True
    calm.hop_to((10.0, A.y), A.name)
    assert calm.jetpack is False  # calm mode never fires the jetpack


def test_bit_sprites_reuse_base_across_flame_phases_and_glow_uses_tight_dirty_bounds(qapp, stage):
    bit = on(B, 80.0)
    frame = bit.picture(ACCENT)
    sprites = bitpet.Sprites(most=3)
    k0, _ = sprites.get(frame, jetpack=(1.0, 0, 1))
    k1, _ = sprites.get(frame, jetpack=(1.0, 1, 1))
    k2, _ = sprites.get(frame, jetpack=(1.0, 2, 1))
    k3, _ = sprites.get(frame, jetpack=(1.0, 3, 1))
    # All four flame phases share one base render and hit-mask; eviction drops oldest instead of clearing all
    assert len(sprites.bases) == 1
    assert sprites.mask(k1) == sprites.mask(k2) == sprites.mask(k3)
    assert len(sprites.kept) == 3 and k0 not in sprites.kept and k3 in sprites.kept

    host, pet, _ = stage()
    settle(qapp, pet)
    glow = pet.stage.glow
    glow.puff(120.0, 90.0, -1.0, 0.5, spark=False)
    glow.puff(124.0, 92.0, -1.0, 0.5, spark=True)
    bounds = glow._puffs_bounds()
    assert not bounds.isNull() and bounds.width() < 40 and bounds.height() < 40
    assert bounds.width() * bounds.height() < host.width() * host.height() // 20
    glow.clear_puffs()
    assert glow._puffs_bounds().isNull() and not glow.isVisible()


def test_extended_jetpack_hover_suspends_mid_air_tracks_cursor_and_lands_cleanly(qapp, stage):
    bit = on(BOTTOM, 60.0)
    assert bit.start_hover(WIDE, HIGH, hold_frames=120)
    assert bit.action == "hover" and bit.jetpack is True and bit.on is None
    airborne_frames = 0
    hover_thrusts = []
    for _ in range(260):
        bit.advance(WIDE, HIGH)
        if bit.action == "hover":
            if bit.y < HIGH - 10.0:
                airborne_frames += 1
            st = bit.jetpack_state()
            assert st is not None
            hover_thrusts.append(st[0])
            pm = bitpet.sprite(bit.picture(ACCENT), jetpack=st)
            assert pm.devicePixelRatio() == float(bitpet.RENDER_SCALE)
        else:
            break
    assert airborne_frames >= 100  # stays suspended mid-air for several seconds
    assert any(t <= 0.78 for t in hover_thrusts)  # uses calm plasma hover thrust
    assert bit.on is not None and bit.jetpack is False and bit.land_bounce > 0

    # Clicking while hovering triggers a joyful spin; double-clicking smoothly lands without stranding Bit
    spin_bit = on(BOTTOM, 60.0)
    assert spin_bit.start_hover(WIDE, HIGH, hold_frames=140)
    for _ in range(45):
        spin_bit.advance(WIDE, HIGH)
    spin_bit.click(10.0)
    assert spin_bit.action == "hover" and spin_bit.hover_spin > 0
    spin_bit.click(10.2)
    live_out(spin_bit)
    assert spin_bit.on is not None and spin_bit.resting()

    # Cursor gaze stays interactive while hovering mid-air on stage
    host, pet, _ = stage()
    settle(qapp, pet)
    assert pet.life.start_hover(*pet.room(), hold_frames=110)
    for _ in range(38):
        pet.step()
        pet.ticker.stop()
    far = host.mapToGlobal(QPoint(pet.at.center().x() + 240, pet.at.top() + 140))
    pet.look_at(far)
    assert pet.life.gaze[0] > 0.4 and pet.life.gaze[1] > 0.3
    pet.go()
    settle(qapp, pet)
    assert pet.life.on is not None and "frames" not in running(pet)

    calm = on(BOTTOM, 60.0)
    calm.calm = True
    assert calm.start_hover(WIDE, HIGH) is False


def test_mouse_fling_bounces_off_walls_and_floors_and_upward_toss_catches_with_jetpack(qapp, stage):
    # Hard sideways throw bounces off the right wall and settles onto a floor
    bit = on(BOTTOM, 80.0)
    bit.y = 30.0
    bit.fling(6.5, -2.5)
    assert bit.action == "fling" and bit.on is None
    saw_wall = False
    for _ in range(260):
        bit.advance(WIDE, HIGH)
        bit.picture(ACCENT)
        if any(ev[0] == "wall" for ev in bit.fx_events):
            saw_wall = True
            bit.fx_events.clear()
        if bit.action != "fling":
            break
    assert saw_wall and bit.on is not None and bit.landed_place is not None and bit.land_bounce > 0

    # Mostly-vertical upward toss catches itself at the apex into a mid-air jetpack hover!
    toss = on(BOTTOM, 60.0)
    toss.y = HIGH - 8.0
    toss.fling(0.4, -4.5)
    caught = False
    for _ in range(80):
        toss.advance(WIDE, HIGH)
        if toss.action == "hover" and toss.jetpack:
            caught = True
            break
    assert caught
    live_out(toss)
    assert toss.on is not None and toss.resting()

    # End-to-end mouse flick on Pet launches a fling and saves its final floor; pausing still drops gently
    host, pet, _ = stage()
    settle(qapp, pet)
    bit_w = pet.stage.bit
    own = own_pixel(bit_w)
    start = bit_w.mapTo(host, own)
    handle = host.windowHandle()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=start)
    for step_i in range(1, 5):
        QTest.qWait(12)
        QTest.mouseMove(handle, start + QPoint(step_i * 45, -step_i * 18))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=start + QPoint(180, -72))
    assert pet.life.action == "fling"
    settle(qapp, pet)
    assert pet.life.on is not None and pet.life.resting() and read_json("config.json")["bit_on"][0] == pet.life.on

    # Dragging and holding still longer than FLING_STALE_S drops gently instead of throwing
    start2 = bit_w.mapTo(host, own_pixel(bit_w))
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=start2)
    for step_i in range(1, 4):
        QTest.qWait(10)
        QTest.mouseMove(handle, QPoint(host.width() // 2 + step_i * 12, host.height() // 3))
    QTest.qWait(100)
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=QPoint(host.width() // 2 + 36, host.height() // 3))
    assert pet.life.action in ("fall", "hop")
    settle(qapp, pet)


def test_grab_spring_pendulum_shake_dizzy_air_shadow_and_drop_guide(qapp, stage):
    bit = on(B, 80.0)
    bit.lift()
    for dx in (5.0, -5.0, 5.0, -5.0):
        bit.pull(dx, -2.0)
    assert bit.drag_shake >= 2.0
    shaken_pose = bit.picture(ACCENT).pose
    assert shaken_pose.eyes == "dizzy" and shaken_pose.blush is True

    # Airborne sprites hide the floating ground shadow while keeping cache separation clean
    sprites = bitpet.Sprites()
    frame = on(B, 80.0).picture(ACCENT)
    k_ground, pm_ground = sprites.get(frame, airborne=False)
    k_air, pm_air = sprites.get(frame, airborne=True)
    assert k_ground != k_air and pm_ground.toImage() != pm_air.toImage()

    # Clicking Bit mid-fall never leaves it stranded in mid-air
    falling = drop_from(80.0, 15.0)
    falling.click(5.0)
    assert falling.action == "fall"
    live_out(falling)
    assert falling.on is not None and falling.resting()

    # Held drop guide highlights cleanly down to the target floor and clears after fade-out
    host, pet, _ = stage()
    settle(qapp, pet)
    handle, _own = lift(host, pet)
    assert not pet.stage.glow.drop_from.isNull()
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=host.rect().center())
    for _ in range(100):
        if not pet.stage.glow.isVisible():
            break
        QTest.qWait(10)
    settle(qapp, pet)
    assert pet.stage.glow.drop_from.isNull()


def test_head_petting_triggers_hearts_blush_and_works_while_hovering(qapp, stage):
    _host, pet, _ = stage()
    settle(qapp, pet)
    # Stroking below Bit's helmet does not pet it
    for nx in (0.3, 0.7, 0.3, 0.7):
        pet.on_pet_move(nx, 0.85)
    assert pet.life.resting()

    # Back-and-forth gentle strokes across Bit's helmet trigger petting with heart eyes, blush, and quip
    for nx in (0.25, 0.75, 0.25, 0.75):
        pet.on_pet_move(nx, 0.25)
    assert pet.life.action == "petted"
    assert pet.life.picture(ACCENT).pose.blush is True
    pet.step()
    assert pet.speech is not None and pet.stage.glow.puffs  # rose sparkles + short quip
    for _ in range(16):
        pet.step()
    pic = pet.life.picture(ACCENT)
    assert pic.pose.eyes == "heart" and any(e.kind == "heart" for e in pic.effects)
    settle(qapp, pet)
    assert pet.life.resting()

    # Existing important speech is never overwritten by a reaction quip
    pet.say("Important alert", look.AMBER)
    pet._pet_cooldown_t = 0.0
    assert pet.life.petted()
    pet.step()
    assert pet.speech == ("Important alert", look.AMBER)
    settle(qapp, pet)

    # Petting while hovering adds mid-air heart reaction without dropping out of hover
    assert pet.life.start_hover(*pet.room(), hold_frames=100)
    for _ in range(36):
        pet.step()
        pet.ticker.stop()
    assert pet.life.petted()
    assert pet.life.action == "hover" and pet.life.hover_heart > 0
    for _ in range(8):
        pet.step()
        pet.ticker.stop()
    hover_pic = pet.life.picture(ACCENT)
    assert hover_pic.pose.eyes == "heart" and hover_pic.pose.blush is True
    assert any(e.kind == "heart" for e in hover_pic.effects) and pet.life.action == "hover"
    pet.go()
    settle(qapp, pet)
    assert pet.life.on is not None


def test_right_click_command_menu_and_follow_cursor_and_tricks(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)

    menu = pet.build_menu()
    labels = [act.text() for act in menu.actions() if not act.isSeparator()]
    assert "Jetpack lift-off" in labels and "Follow cursor" in labels and "Jetpack trick" in labels
    assert "Dance" in labels and "Sit on edge" in labels and "Switch to calm mode" in labels
    menu.deleteLater()

    # Edge-dangle sitting swings legs and breathes gently while staying on its floor
    assert pet.command("dangle")
    assert pet.life.action == "dangle"
    for _ in range(10):
        pet.step()
        pet.ticker.stop()
    d_pose = pet.life.picture(ACCENT).pose
    assert d_pose.sitting is True
    pet.go()
    settle(qapp, pet)
    assert pet.life.resting()

    # Aerobatic jetpack trick runs figure-8/barrel show and lands cleanly with zero leftover fx
    assert pet.command("trick")
    assert pet.life.action == "hover" and pet.life.hover_trick in ("figure8", "barrel")
    settle(qapp, pet)
    assert pet.life.on is not None and not pet.stage.glow.has_fx() and "frames" not in running(pet)

    # Follow-cursor mode steers toward a moved target and stops cleanly on toggle
    target_pt = host.mapToGlobal(QPoint(host.width() // 2, host.height() // 3))
    assert pet.command("follow", target_pt)
    assert pet.life.action == "hover" and pet.life.hover_follow is True
    for _ in range(35):
        pet.step()
        pet.ticker.stop()
    pet.life.follow_target = (pet.life.x + 25.0, max(5.0, pet.life.y - 10.0))
    start_x = pet.life.x
    for _ in range(12):
        pet.step()
        pet.ticker.stop()
    assert pet.life.x > start_x + 2.0  # actively steering toward cursor target
    assert pet.command("follow")  # toggles off -> graceful descent
    assert pet.life.hover_follow is False
    pet.go()
    settle(qapp, pet)
    assert pet.life.on is not None and pet.life.resting()

    # fly_to sends Bit straight to a screen spot to hover
    assert pet.fly_to(target_pt)
    assert pet.life.action == "hover" and pet.life.jetpack is True
    settle(qapp, pet)
    assert pet.life.on is not None


def test_wall_impact_squash_motion_trails_rings_and_floor_skid(qapp, stage):
    # Side wall bonk produces vertical stretch squash + bang effect
    bit = on(BOTTOM, WIDE - 2.0)
    bit.y = 30.0
    bit.fling(6.5, -1.0)
    bit.advance(WIDE, HIGH)
    assert bit.wall_squash == bitpet.WALL_SQUASH_FRAMES and bit.wall_dir == (-1, 0)
    bonk = bit.picture(ACCENT)
    assert bonk.pose.squash > 1.10 and any(e.kind == "bang" for e in bonk.effects)

    # Ceiling bonk produces flat downward squash
    ceil_bit = on(BOTTOM, 50.0)
    ceil_bit.y = 1.0
    ceil_bit.fling(1.0, -5.0)
    ceil_bit.advance(WIDE, HIGH)
    assert ceil_bit.wall_squash == bitpet.WALL_SQUASH_FRAMES and ceil_bit.wall_dir == (0, 1)
    assert ceil_bit.picture(ACCENT).pose.squash < 0.88

    # Motion trails & shock rings paint and clear cleanly on stage during a fast throw
    _host, pet, _ = stage()
    settle(qapp, pet)
    wide, _high = pet.room()
    pet.life.x = max(0.0, wide - 14.0)  # deterministic right-wall impact regardless of Qt dock titlebar metrics
    pet.life.y = 24.0
    pet.life.fling(6.8, -1.5)
    saw_trail = False
    saw_ring = False
    for _ in range(90):
        pet.step()
        pet.ticker.stop()
        if pet.stage.glow.trails:
            saw_trail = True
        if pet.stage.glow.rings:
            saw_ring = True
        if pet.life.resting() and not pet.stage.glow.has_fx():
            break
    assert saw_trail and saw_ring
    pet.go()
    settle(qapp, pet)
    assert not pet.stage.glow.has_fx() and "frames" not in running(pet)

    # Idle breathing animates squash smoothly while resting stays strictly identical frame-to-frame
    breather = on(B, 80.0)
    breather.start("idle", 40)
    squashes = set()
    for _ in range(18):
        breather.advance(WIDE, HIGH)
        squashes.add(breather.picture(ACCENT).pose.squash)
    assert len(squashes) >= 2


def test_jetpack_speed_stays_smooth_and_readable_across_wide_windows():
    import math

    wide_w, wide_h = 480.0, 260.0
    left_floor = bitpet.Ledge("left", 40.0, 0.0, 140.0)
    right_floor = bitpet.Ledge("right", 220.0, 320.0, 480.0)
    bottom = bitpet.Ledge(bitpet.WINDOW_FLOOR, wide_h, 0.0, wide_w)
    floors = (left_floor, right_floor, bottom)

    # Cross-window jetpack hop
    bit = on(left_floor, 10.0, floors=floors)
    bit.hop_to((460.0, right_floor.y), right_floor.name, jetpack=True, style="arc")
    max_step = 0.0
    for _ in range(300):
        px, py = bit.x, bit.y
        bit.advance(wide_w, wide_h)
        if bit.action != "hop":
            break
        max_step = max(max_step, math.hypot(bit.x - px, bit.y - py))
    assert bit.on == right_floor.name and max_step <= 4.0

    # Wide-window hover takeoff + drift + landing
    bit2 = on(left_floor, 10.0, floors=floors)
    assert bit2.start_hover(wide_w, wide_h, dest=((450.0, right_floor.y), right_floor.name), hold_frames=40)
    max_hover_step = 0.0
    for _ in range(400):
        px, py = bit2.x, bit2.y
        bit2.advance(wide_w, wide_h)
        if bit2.action != "hover":
            break
        max_hover_step = max(max_hover_step, math.hypot(bit2.x - px, bit2.y - py))
    assert bit2.on == right_floor.name and max_hover_step <= 4.0


def test_expressive_fall_flare_wind_and_aerodynamic_glide_banking(qapp, stage):
    """Tall drops show multi-stage fall shock -> rush -> last-instant jetpack brace flare & floor fx,
    while aerodynamic hover glides update spring-smoothed air_lean and leave luminous trails."""
    bit = drop_from(115.0, 5.0)
    saw_flare = False
    fx_seen: set[str] = set()
    for _ in range(120):
        bit.advance(WIDE, HIGH)
        bit.picture(ACCENT)
        if bit.fall_flare:
            saw_flare = True
        for ev in bit.fx_events:
            fx_seen.add(ev[0])
        bit.fx_events.clear()
        if bit.action != "fall":
            break
    assert bit.on == bitpet.WINDOW_FLOOR
    assert saw_flare
    assert "floor" in fx_seen and "ring" in fx_seen
    assert bit.eyes == "happy"

    # Hover glide updates spring-smoothed air_lean smoothly and spawns luminous trails in Glow
    _host, pet, _ = stage()
    pet.life.start_hover(*pet.room(), hold_frames=16)
    max_lean = 0.0
    saw_trail = False
    for _ in range(160):
        pet.step()
        pet.ticker.stop()
        max_lean = max(max_lean, abs(pet.life.air_lean))
        if pet.stage.glow.trails:
            saw_trail = True
        if pet.life.on is not None:
            break
    assert max_lean > 1.0
    assert saw_trail
    assert pet.life.on is not None


# --- a session's question ------------------------------------------------------------------------


def asks(pet: bitpet.Pet, asked: dict[str, str], where=lambda sid: None, open_now=("a", "b", "c"), working: int = 0) -> list[str]:
    """A reading with these questions open, as the window hands it on (main.take)."""
    pet.set_mood(working, len(asked), asking=len(asked))
    return pet.set_questions(asked, open_now, where)


def test_a_question_brings_bit_to_its_row_curious_and_no_call(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    row, sessions = row_in(host)
    assert asks(pet, {"a": "Auth method"}, lambda sid: row if sid == "a" else None) == ["a"]
    assert pet.life.action != "call" and pet.life.planned
    aimed(qapp, pet)
    assert pet.life.then == "ask" and "call" not in play_till(pet, "ask")
    bit = pet.stage.bit.geometry()
    assert feet(pet) == floor_of(host, "Sessions") and bit.right() + 1 == sessions.left() + 20 + 300 - bitpet.EDGE
    pet.life.beat = 20
    assert [e.kind for e in pet.life.picture(pet.accent).effects] == ["ask"]
    assert asks(pet, {"a": "Auth method"}, lambda sid: row) == []  # the same one: once
    pet.go()
    settle(qapp, pet)
    assert pet.life.resting() and running(pet) == {"blink", "move", "ask"}  # strolls on, never dozes off, no call
    assert pet.asker.interval() == bitpet.ASK_AGAIN_MS
    assert asks(pet, {"a": "Which database"}, lambda sid: row) == ["a"] and pet.life.planned  # another question


def test_a_question_open_for_long_is_a_small_reminder_where_bit_stands(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    asks(pet, {"a": "Auth method"})
    aimed(qapp, pet)
    pet.go()
    settle(qapp, pet)
    at = pet.at
    pet.asker.stop()
    pet.ask_again()
    aimed(qapp, pet)
    assert pet.life.action == "ask" and pet.at == at
    pet.go()
    settle(qapp, pet)
    assert "ask" in running(pet) and "call" not in running(pet)


def test_an_answer_is_a_short_nod_and_a_session_closed_is_none(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    asks(pet, {"a": "Auth method"})
    aimed(qapp, pet)
    assert pet.life.action == "ask"
    asks(pet, {}, working=1)
    assert pet.life.action == "yes" and "ask" not in running(pet)
    settle(qapp, pet)
    asks(pet, {"a": "Auth method"})
    aimed(qapp, pet)
    asks(pet, {}, open_now=())
    assert pet.life.resting()


def test_answered_on_the_way_there_bit_nods_where_it_is(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    row, _ = row_in(host)
    asks(pet, {"a": "Auth method"}, lambda sid: row)
    aimed(qapp, pet)
    asks(pet, {}, working=1)
    assert pet.life.goal is None and pet.life.action == "yes" and pet.life.then != "ask"


def test_several_questions_bring_no_running_to_and_fro(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    row, _ = row_in(host)
    at = pet.at
    assert asks(pet, {"a": "One", "b": "Two", "c": "Three"}, lambda sid: row) == ["a", "b", "c"]
    aimed(qapp, pet)
    assert pet.life.action == "ask" and pet.life.goal is None and pet.at == at
    pet.go()
    settle(qapp, pet)
    asks(pet, {"b": "Two", "c": "Three"}, lambda sid: row)
    assert pet.life.action == "yes" and pet.at == at


def test_a_permission_comes_before_a_question_and_the_question_after_it(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    pet.set_mood(0, 2, asking=1)
    assert pet.life.action == "call" and pet.life.waiting == 1
    pet.set_questions({"a": "Auth method"}, ("a", "b"), lambda sid: None)
    assert pet.life.action == "call" and not pet.life.planned
    settle(qapp, pet)
    assert "call" in running(pet)
    pet.set_mood(1, 1, asking=1)  # the permission given
    pet.set_questions({"a": "Auth method"}, ("a", "b"), lambda sid: None)
    aimed(qapp, pet)
    assert pet.life.action == "ask"


def test_calm_no_motion_held_and_away_a_question_moves_bit_little_or_not_at_all(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    row, _ = row_in(host)
    pet.set_way("calm")
    settle(qapp, pet)
    at = pet.at
    asks(pet, {"a": "Auth method"}, lambda sid: row)
    assert not pet.life.planned and pet.life.resting() and pet.life.eyes in ("left", "right") and pet.at == at
    asks(pet, {}, working=1)
    assert pet.life.resting() and pet.life.eyes == "happy"
    pet.set_way("pixels")
    settle(qapp, pet)
    pet.set_motion("off")
    assert asks(pet, {"a": "Auth method"}, lambda sid: row) == ["a"]  # the window says it all the same
    assert running(pet) == set() and pet.life.resting()
    pet.set_motion("full")
    asks(pet, {})
    settle(qapp, pet)
    pet.hand = QPoint(5, 5)
    asks(pet, {"a": "Auth method"}, lambda sid: row)
    assert not pet.life.planned
    pet.hand = None
    pet.go()
    assert pet.life.planned  # let go: now


def test_the_clocks_bit_counts_a_question_as_before(qapp, stage):
    _, pet, _ = stage()
    told = []

    class Peek:
        def tell(self, *_): ...
        def set_mood(self, *mood): told.append(mood)
    pet.set_peek(Peek())
    pet.set_mood(1, 2, asking=1)
    pet.set_peek(Peek())
    assert told == [(0, 0), (1, 2), (1, 2)] and pet.life.waiting == 1


@pytest.mark.parametrize(("asked", "said"), [
    ("Auth method", "api asks: Auth method?"), ("Which one?", "api asks: Which one?"),
    ("Auth method +2", "api asks: Auth method? (+2)"), ("C or C ++", "api asks: C or C ++?"),
    ("plan ready", "api: plan ready, your OK?"), ("asks you", "api asks you something")])
def test_a_questions_words(asked, said):
    assert bitpet.question_words("api", asked) == said


@pytest.mark.parametrize("state", ["idle", "done", "resting", "teamwait", "busy", "aside"])
def test_a_session_idle_or_at_work_is_no_reason_to_call(state):
    at_rest = Session("s", Path("s.jsonl"), exit=Exit.RUNNING, live_state=state)
    assert bitpet.mood([at_rest])[1] == 0 and bitpet.questions([at_rest]) == {}


def test_in_the_air_its_flames_are_seen_under_bit_and_take_no_click(qapp, stage):
    """They reach out of Bit's own box, and the window shows all of them (they were cut off at Bit's own pixels: hardly
    anything was left of them); what is under them still gets its clicks."""
    host, pet, _ = stage()
    settle(qapp, pet)
    wide, high = pet.room()
    assert pet.life.start_hover(wide, high, air_spot=(wide * 0.6, high * 0.5), hold_frames=60)
    for _ in range(30):
        pet.step()
        pet.ticker.stop()
    assert pet.life.jetpack_state()[0] > 0.9  # under way
    pet.stage.glow.clear_puffs()
    image, own = host.grab().toImage(), pet.stage.bit.mask().translated(pet.at.topLeft())
    flames = [QPoint(x, y) for y in range(pet.at.bottom() - 8, pet.at.bottom() + 14)
              for x in range(pet.at.left() - 6, pet.at.right() + 6)
              if not own.contains(QPoint(x, y)) and image.pixelColor(x, y).red() > 200
              and image.pixelColor(x, y).red() - image.pixelColor(x, y).blue() > 90]
    assert len(flames) > 20
    picture = pet.stage.picture
    assert picture.geometry() == bitfine.around(pet.at) and pet.stage.bit.geometry() == pet.at
    assert picture.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert not {host.childAt(at) for at in flames} & {picture, pet.stage.bit}


def test_under_way_a_line_comes_out_of_each_flame_and_goes_on_from_where_it_was(qapp, stage):
    _host, pet, _ = stage()
    settle(qapp, pet)
    wide, high = pet.room()
    assert pet.life.start_hover(wide, high, air_spot=(wide * 0.9, high * 0.3), hold_frames=60)
    for _ in range(60):
        pet.step()
        pet.ticker.stop()
    hot = [line for line in pet.stage.glow.trails if line[6] == 3.0]
    assert len(hot) >= 10 and len(hot) % 2 == 0
    assert all(tuple(old[2:4]) == tuple(new[0:2]) for old, new in zip(hot, hot[2:], strict=False))  # two unbroken ones
    assert hot[0][4] < hot[-1][4] and hot[0][5] < hot[-1][5]  # cooler and thinner the older


# --- news in Space: up to the session's head ---------------------------------------------------------------------


def in_space(host, pet, heads: dict[str, QRect], beside: dict[str, QRect]) -> None:
    """Space stood in for: where the heads are and the free places by them, on the screen."""
    pet.set_guide(lambda sid, size: QRect(beside[sid].topLeft(), size) if sid in beside else None, heads.get)


def test_news_in_space_takes_bit_up_beside_the_head_and_home_again(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    head = place(host, 500, 200, 40, 40)
    in_space(host, pet, {"a": head}, {"a": place(host, 548, 184, 1, 1)})
    home, at_head = (pet.life.x, pet.life.y, pet.life.on), 0
    pet.set_wanting(["a"])
    pet.needs_you(lambda: head, "a")
    aimed(qapp, pet)
    assert pet.life.visiting == "call" and pet.guide.isActive()
    for _ in range(600):
        pet.step()
        pet.ticker.stop()
        asc = pet.life.hover_phase[0]
        if pet.life.there() and pet.life.beat > asc + 10:
            at_head += 1
            assert not pet.at.intersects(in_window_of(host, head)) and pet.life.direction == -1  # beside it, turned to it
        if pet.life.resting():
            break
    assert at_head > 100 and pet.life.on == home[2] and abs(pet.life.x - home[0]) < 1


def in_window_of(host, rect: QRect) -> QRect:
    return QRect(host.mapFromGlobal(rect.topLeft()), rect.size())


def test_with_several_waiting_it_goes_to_the_one_that_waits_longest_and_three_are_an_alarm_once(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    heads = {sid: place(host, 200 + 200 * n, 200, 40, 40) for n, sid in enumerate("abc")}
    in_space(host, pet, heads, {sid: place(host, 248 + 200 * n, 184, 1, 1) for n, sid in enumerate("abc")})
    pet.set_wanting(["b"])
    pet.set_wanting(["a", "b"])  # read first, but there later
    assert pet.wanting == ["b", "a"]
    pet.needs_you(lambda: heads["a"], "a")
    aimed(qapp, pet)
    assert (pet.visited, pet.life.visiting) == ("b", "call")
    pet.set_wanting(["a", "b", "c"])
    for want in ("alarm", "call"):
        pet.needs_you(lambda: heads["c"], "c")
        aimed(qapp, pet)
        assert (pet.visited, pet.life.visiting) == ("b", want)


def test_answered_while_bit_is_there_it_goes_home_and_a_head_that_moves_is_followed(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    beside = {"a": place(host, 548, 184, 1, 1)}
    in_space(host, pet, {"a": place(host, 500, 200, 40, 40)}, beside)
    pet.set_wanting(["a"])
    pet.needs_you(lambda: None, "a")
    aimed(qapp, pet)
    for _ in range(pet.life.hover_phase[0] + 20):
        pet.step()
        pet.ticker.stop()
    was = pet.at.x()
    beside["a"] = place(host, 608, 184, 1, 1)
    pet.keep_beside()
    for _ in range(50):
        pet.step()
        pet.ticker.stop()
    assert abs(pet.at.x() - was - 60) <= 2
    beside.clear()  # no room by it now: it stays where it is
    pet.keep_beside()
    assert pet.life.there()
    pet.set_wanting([])
    assert not pet.life.there() and pet.life.action == "hover"
    pet.keep_beside()
    assert not pet.guide.isActive()


def test_no_room_by_the_head_or_calm_and_it_goes_along_its_floor_as_before(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    row, _ = row_in(host)
    in_space(host, pet, {"a": row}, {})
    pet.needs_you(lambda: row, "a")
    aimed(qapp, pet)
    assert pet.life.then == "call" and not pet.life.visiting
    pet.life.rest()
    in_space(host, pet, {"a": row}, {"a": row})
    pet.set_motion("calm")
    pet.needs_you(lambda: row, "a")
    aimed(qapp, pet)
    assert not pet.life.visiting


def test_one_stopped_at_a_limit_worries_it_and_a_call_is_never_lost_to_that(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    pet.stopped(lambda: None)
    aimed(qapp, pet)
    assert pet.life.action == "worried"
    pet.life.rest()
    pet.needs_you(lambda: None)
    pet.stopped(lambda: None)
    aimed(qapp, pet)
    assert pet.life.action == "call"


def test_what_it_says_up_there_is_off_the_head(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    speech, off = pet.stage.speech, QRect(300, 200, 40, 40)
    for over in (QRect(350, 190, 66, 48), QRect(224, 190, 66, 48), QRect(287, 145, 66, 48), QRect(287, 270, 66, 48)):
        speech.hush()
        speech.gone = float("-inf")  # long ago: the side is picked anew
        speech.say("3 need you, api (shop) the longest", "#ffffff", over, 41, off)
        assert not speech.stands.intersects(off) and not speech.stands.intersects(over)


# --- how often what (bitoften) -------------------------------------------------------------------------------------


@pytest.mark.parametrize("working", (0, 2))
def test_flights_come_by_the_table_and_never_two_on_end(working):
    life = bitpet.Life(random.Random(5))
    life.set_mood(working, 0)
    floors = (bitpet.Ledge("left", 40.0, 0.0, 90.0), bitpet.Ledge("right", 40.0, 300.0, 460.0), bitpet.Ledge("window", 270.0, 0.0, 478.0))
    flew, runs = [], 0
    for _ in range(3000):
        life.rest()
        life.set_ledges(floors)
        life.put_on("window", 0.5)
        life.next_move(478.0, 270.0)
        flew.append(life.action in ("hover", "hop"))
        runs += len(flew) > 1 and flew[-1] and flew[-2]
    table = bitoften.AT_WORK if working else bitoften.ABOUT
    fly = sum(bitoften.FLIGHTS.values())
    assert runs == 0 and abs(sum(flew) / len(flew) - fly / (fly + sum(table.values()))) < 0.03
    assert max(bitoften.FLIGHTS["across"] / len(bitpet.JET_STYLES), *(n for kind, n in bitoften.FLIGHTS.items() if kind != "across")) <= 10
    assert set(table) <= set(bitmoves.TRAITS) | {"dangle"} and table["idle"] and "idea" in bitacts.ACTS


def test_who_needs_you_and_who_was_stopped_since_the_last_reading():
    def one(sid: str, exit_=Exit.RUNNING, state="busy", at=0, **more) -> Session:
        return Session(sid, Path(f"{sid}.jsonl"), exit=exit_, live_state=state, last_active=datetime(2026, 12, 24, 12, at), **more)

    now = [one("late", state="waiting", at=9), one("early", state="waiting", at=2), one("busy"), one("hid", state="waiting")]
    assert bitpet.wanting(now, ["hid"]) == ["early", "late"]
    now[0].since, now[1].since = datetime(2026, 12, 24, 11), datetime(2026, 12, 24, 11, 30)  # since when is known
    assert bitpet.wanting(now, ["hid"]) == ["late", "early"]
    lost, cut = {"exit_": Exit.KILLED, "status": Status.DROPPED}, one("cut", Exit.KILLED, status=Status.CUT_OFF)
    before = {"lost": one("lost"), "cut": one("cut"), "busy": one("busy"), "old": one("old", **lost), "limit": one("limit")}
    after = {"lost": one("lost", **lost), "cut": cut, "busy": one("busy"), "old": before["old"], "new": one("new", **lost),
             "limit": one("limit", state="idle", resets=datetime(2026, 12, 24, 18))}
    assert bitpet.stopped(before, after) == ["lost", "limit"]  # not the one cut off: you may have closed it at work
    assert bitpet.stopped(after, after) == [] and bitpet.stopped(before, after, ["lost", "limit"]) == []


@pytest.mark.parametrize("beside", ((548, 184), (418, 184), (491, 118), (545, 238)))
@pytest.mark.parametrize("home", (0.02, 0.45, 0.56, 0.62, 0.98))
def test_on_its_way_up_and_home_it_flies_round_the_head_and_its_name(qapp, stage, home, beside):
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.life.put_on(bitpet.WINDOW_FLOOR, home)
    pet.life.rest()
    head = place(host, 500, 200, 40, 40)
    in_space(host, pet, {"a": head}, {"a": place(host, *beside, 1, 1)})
    pet.done(None, None, lambda: head, "a")
    aimed(qapp, pet)
    assert pet.life.visiting == "cheer"
    seen, taken = set(), in_window_of(host, head).adjusted(0, 0, 0, 20)
    for _ in range(900):
        pet.step()
        pet.ticker.stop()
        if pet.life.action != "hover":
            break
        seen.add("there" if pet.life.there() else "home")
        assert not pet.at.adjusted(7, 0, -7, 0).intersects(taken), (pet.at, pet.life.beat, pet.life.hover_phase)
    assert seen == {"there", "home"} and pet.life.on == bitpet.WINDOW_FLOOR


# --- the week's present (Wrapped, on Fridays) ----------------------------------------------------------------

def test_a_present_comes_out_of_the_figure_eight_and_is_opened_where_bit_lands():
    bit = on(BOTTOM, 40.0)
    bit.present(WIDE, HIGH)
    assert bit.action == "hover" and bit.hover_trick == "figure8" and not bit.quip_event
    seen = []
    while bit.moving():
        bit.advance(WIDE, HIGH)
        made = bit.picture(ACCENT)
        seen.append((bit.action, made.pose.prop, sum(e.kind == "pixel" for e in made.effects), bit.jetpack_state() is not None))
        assert len(seen) < 1000
    flown = [one for one in seen if one[0] == "hover"]
    opened = [one for one in seen if one[0] == "gift"]
    assert flown[0][1] is None and flown[-1][1] == "present" and any(one[2] > 5 for one in flown)  # squares become a box
    assert [prop for prop, _ in itertools.groupby(one[1] for one in opened)] == ["present", "opened", None]
    assert max(one[2] for one in opened) >= 10 and not any(one[3] for one in opened)
    assert bit.on is not None and bit.action == bitpet.REST and seen[-1][1] is None


def test_a_present_is_let_go_for_a_session_that_needs_you():
    bit = on(BOTTOM, 40.0)
    bit.present(WIDE, HIGH)
    for _ in range(60):
        bit.advance(WIDE, HIGH)
    bit.set_mood(0, 1)
    bit.call()
    seen = set()
    while bit.moving():
        bit.advance(WIDE, HIGH)
        seen.add(bit.action)
    assert "gift" not in seen and "call" in seen


def test_calm_a_present_is_opened_where_bit_stands():
    bit = on(BOTTOM, 40.0)
    bit.calm = True
    bit.present(WIDE, HIGH)
    assert bit.action == "gift" and bit.quip_event == "gift"
    live_out(bit)
    assert (bit.x, bit.on) == (40.0, BOTTOM.name)


def test_a_present_is_for_the_wrapped_only():
    assert "gift" in bitacts.ACTS and "gift" not in {*bitoften.ABOUT, *bitoften.AT_WORK, *bitoften.FLIGHTS, *bitmoves.TRAITS}


def test_a_present_waits_till_bit_is_free_that_day_only(qapp, stage):
    _, pet, _ = stage()
    pet.life.set_mood(0, 1)
    pet.present()
    assert pet.gift_due is not None and pet.life.action != "hover"
    pet.life.set_mood(0, 0)
    pet.life.rest()
    pet.arm()
    assert pet.gift_due is None and pet.life.action == "hover" and pet.life.gift and pet.ticker.isActive()
    settle(qapp, pet)
    assert pet.life.resting()
    pet.gift_due = date.today() - timedelta(days=1)
    pet.arm()
    assert pet.gift_due is None and pet.life.resting()


def test_a_present_does_not_wait_for_ever_for_those_who_need_you(qapp, stage, monkeypatch):
    _, pet, _ = stage()
    clock = [1000.0]
    monkeypatch.setattr(bitpet.time, "monotonic", lambda: clock[0])
    pet.set_wanting(["a"])
    pet.life.set_mood(0, 1)
    pet.present()

    def comes(after: float) -> bool:
        """Whether it does, asked between two calls."""
        clock[0] += after
        pet.life.rest()
        pet.arm()
        return pet.gift_due is None

    assert not comes(bitpet.GIFT_WAITS - 5)
    pet.set_wanting(["a", "b"])  # somebody new
    assert not comes(10)
    pet.set_wanting(["b"])  # one answered: nobody new
    pet.life.call()
    clock[0] += bitpet.GIFT_CALM
    pet.arm()
    assert pet.gift_due is not None  # not in the middle of a call
    assert comes(0) and pet.life.action == "hover" and pet.life.gift
    seen = set()
    while pet.life.moving():
        pet.life.advance(*pet.room())
        seen.add(pet.life.action)
    assert "gift" in seen  # and it is opened, though one is waiting


@pytest.mark.parametrize("cli", ["codex", "agy"])
def test_another_clis_session_that_asks_counts_as_asking_and_not_at_work(cli):
    asks = Session("s", Path("s.jsonl"), exit=Exit.RUNNING, live_state="busy", cli=cli, asked="Auth method")
    works = Session("w", Path("w.jsonl"), exit=Exit.RUNNING, live_state="busy", cli=cli)
    assert bitpet.mood([asks, works]) == (1, 1) and bitpet.wanting([asks, works]) == ["s"]
    assert bitpet.questions([asks, works]) == {"s": "Auth method"}
