"""Bit thrown, and in its tricks on the jetpack: the ways it goes (bitflight, bitstunts), and how its life and the window
fly them."""

from __future__ import annotations

import itertools
import math
import random
import time
import types

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QPlainTextEdit, QTextEdit, QWidget
from test_desktop_bitpet import own_pixel, qapp, running, settle, stage  # noqa: F401 - fixtures too

from tabmancer.bitart import ACCENT
from tabmancer.desktop import bitfine, bitoften, bitpet, bitspeech, bitstunts
from tabmancer.desktop.bitflight import Flight
from tabmancer.desktop.bitstunts import Floor, Sky
from tabmancer.desktop.permitcard import PermitCard
from tabmancer.desktop.spacebubble import AnswerCard
from tabmancer.desktop.tour import TourOverlay
from tabmancer.desktop.updatecard import UpdateCard

SIZES = ((1500, 900), (900, 600), (2500, 1400), (700, 400), (426, 228))


def sky(wide: float, high: float) -> Sky:
    return Sky(wide, high, (Floor("window", high - 24, 33, wide - 33), Floor("a", 60, 33, wide * 0.3),
                            Floor("b", 40 + high * 0.45, wide * 0.35, wide - 33), Floor("slim", high * 0.3, wide * 0.4, wide * 0.4 + 5, True)))


def flown(plan, room: Sky) -> list:
    flight, seen = Flight(plan.pieces), []
    while not flight.over():
        now = flight.by(1 / 60)
        assert 32 <= now.at[0] <= room.wide - 32 and 23 <= now.at[1] <= room.high - 23, now
        seen.append(now)
    return seen


@pytest.mark.parametrize("size", SIZES)
def test_a_throw_any_way_and_any_speed_stays_in_the_room_and_ends_on_a_floor_within_three_seconds(size):
    rng, room = random.Random(3), sky(*size)
    for _ in range(150):
        at = rng.uniform(33, size[0] - 33), rng.uniform(24, size[1] - 24)
        way, quick = rng.uniform(0, math.tau), rng.uniform(120, 4000)
        plan, onto = bitstunts.throw(at, (quick * math.cos(way), quick * math.sin(way)), room)
        seen = flown(plan, room)
        assert len(seen) <= 3.05 * 60
        for was, now in itertools.pairwise(seen):  # no jump, and through no floor on its way down but the one it lands on
            assert math.dist(was.at, now.at) < 55 and abs(now.at[0] - was.at[0] - (was.speed[0] + now.speed[0]) / 120) < 8
        if onto is not None:
            floor = next(one for one in room.floors if one.name == onto)
            assert abs(seen[-1].at[1] - floor.y) < 0.5 and floor.left - 0.5 <= seen[-1].at[0] <= floor.right + 0.5
            assert math.hypot(*seen[-1].speed) < 60


def test_thrown_harder_it_goes_faster_and_does_no_more_on_its_way():
    for size in ((1500, 900), (900, 600)):
        room, tops = sky(*size), []
        for quick in (500, 1000, 1700, 2300, 5000):
            for way in (1, -1):
                for x in (0.2, 0.5, 0.8):
                    plan, _ = bitstunts.throw((size[0] * x, size[1] * 0.47), (way * quick * 0.95, -quick * 0.2), room)
                    seen = flown(plan, room)
                    assert [piece.act for piece in plan.pieces if piece.act not in ("startled", "glide", "turn")] == ["brake", "down"]
                    assert max(now.roll for now in seen) - min(now.roll for now in seen) < 270  # never once round
                    if way > 0 and x == 0.2:
                        tops.append(max(math.hypot(*now.speed) for now in seen))
        assert tops == sorted(tops) and tops[0] >= 480 and (size[0] < 1500 or tops[-1] >= 2200)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("names", [*((name,) for name in bitstunts.TRICKS), *bitstunts.SHOWS])
def test_a_trick_stays_in_the_room_or_is_not_done(size, names):
    rng, room = random.Random(5), sky(*size)
    done = 0
    for floor in [one for one in room.floors if not one.slim] * 4:
        found = bitstunts.trick(names, (rng.uniform(floor.left, floor.right), floor.y), room, rng)
        if found is None:
            continue
        done += 1
        seen, onto = flown(found[0], room), next(one for one in room.floors if one.name == found[1])
        assert not onto.slim and abs(seen[-1].at[1] - onto.y) < 0.5
        assert max(math.hypot(*now.push) for now in seen) < 13_000
    assert done >= 10 if size[1] >= 900 else done == 0 if size[1] < 300 else True


def test_a_trick_keeps_off_faces_and_is_not_done_where_they_are_all_over():
    room, faces = sky(1500, 900), [(600.0, 300.0, 660.0, 380.0), (1000.0, 500.0, 1060.0, 580.0)]
    for seed in range(20):
        found = bitstunts.trick(("figure8",), (400.0, 876.0), room, random.Random(seed), faces)
        if found is not None:
            assert bitstunts.seconds_over([now.at for now in flown(found[0], room)], 1 / 60, faces) < 0.6
    everywhere = [(float(x), 0.0, x + 60.0, 800.0) for x in range(0, 1500, 120)]
    assert bitstunts.trick(("figure8",), (400.0, 876.0), room, random.Random(1), everywhere) is None


def test_where_there_is_open_sky_a_trick_is_rather_there_than_before_a_panel():
    room, panels = sky(1500, 900), [(1100.0, 0.0, 1500.0, 900.0)]
    over = [[bitstunts.seconds_over([now.at for now in flown(bitstunts.trick(("loop",), (900.0, 876.0), room, random.Random(seed), (), given)[0], room)],
                                    1 / 60, panels) for seed in range(25)] for given in ((), panels)]
    assert sum(over[1]) < 0.7 * sum(over[0])


def test_asked_for_a_trick_it_takes_the_best_way_there_is_and_by_itself_none_over_faces():
    room, everywhere = sky(1500, 900), [(0.0, 0.0, 1500.0, 900.0)]
    assert bitstunts.trick(("loop",), (700.0, 876.0), room, random.Random(1), everywhere) is None
    assert bitstunts.trick(("loop",), (700.0, 876.0), room, random.Random(1), everywhere, asked=True) is not None


# --- its life -----------------------------------------------------------------------------------------------------

WIDE, HIGH = 478.0, 284.0  # octant pixels: a window of 1500 x 900
FLOORS = (bitpet.Ledge("left", 40.0, 0.0, 90.0), bitpet.Ledge("right", 40.0, 300.0, 460.0), bitpet.Ledge(bitpet.WINDOW_FLOOR, HIGH, 0.0, WIDE))


def standing(seed: int = 3) -> bitpet.Life:
    bit = bitpet.Life(random.Random(seed))
    bit.set_ledges(FLOORS)
    bit.put_on(bitpet.WINDOW_FLOOR, 0.5)
    bit.rest()
    return bit


def fly(bit: bitpet.Life, wide: float = WIDE, high: float = HIGH, most: int = 900) -> int:
    for n in range(most):
        if bit.action not in bitpet.FLYING:
            return n
        bit.advance(wide, high, 1 / 60)
        bit.picture(ACCENT)
        assert 0 <= bit.x <= wide and 0 <= bit.y <= high
    raise AssertionError("still flying")


def test_every_trick_comes_never_the_same_twice_and_slower_by_itself_than_when_asked():
    bit, seen, took = standing(), [], {}
    for asked in (True, False):
        for trick in (*bitstunts.TRICKS, "show"):
            bit.rng.seed(8)
            bit.put_on(bitpet.WINDOW_FLOOR, 0.5)
            assert bit.start_trick(WIDE, HIGH, trick, asked=asked) and bit.action == "stunt" and bit.last_trick == trick
            took[trick, asked] = fly(bit)
            assert bit.on is not None
    assert all(1.3 < took[trick, False] / took[trick, True] < 1.55 for trick in bitstunts.TRICKS)
    last = ""
    for _ in range(400):
        kind = bitoften.flight(bit.rng, last)
        assert kind != last
        last = kind if kind not in ("across", "float") else last
        seen.append(kind)
    assert set(seen) == set(bitoften.FLIGHTS)
    tricks = sum(often for kind, often in bitoften.FLIGHTS.items() if kind not in ("across", "float"))
    assert tricks == 22 and sum(bitoften.FLIGHTS.values()) == 51  # more tricks, no more flights


def test_after_its_show_it_bows():
    bit = standing()
    assert bit.start_trick(WIDE, HIGH, "show")
    fly(bit)
    for _ in range(40):
        bit.advance(WIDE, HIGH)
    assert bit.action == "bow"


def test_by_itself_it_does_no_trick_where_it_would_be_in_the_way():
    bit = standing()
    bit.may_trick = False
    for _ in range(300):
        bit.put_on(bitpet.WINDOW_FLOOR, 0.5)
        bit.rest()
        bit.next_move(WIDE, HIGH)
        assert bit.action != "stunt"


@pytest.mark.parametrize("start", ("throw", "trick"))
def test_the_window_smaller_or_its_floor_gone_while_it_flies_it_lands_in_what_there_is(start):
    for frames in range(5, 130, 15):
        for wide, high, floors in ((250.0, 150.0, (bitpet.Ledge(bitpet.WINDOW_FLOOR, 150.0, 0.0, 250.0),)), (WIDE, HIGH, FLOORS[2:]), (600.0, 400.0, FLOORS[:2])):
            bit = standing(frames)
            if start == "throw":
                bit.lift()
                bit.y = 120.0
                bit.fling(12.0, -4.0)
            else:
                assert bit.start_trick(WIDE, HIGH, "dive")
            for _ in range(frames):
                bit.advance(WIDE, HIGH, 1 / 60)
            if bit.action not in bitpet.FLYING:
                continue
            bit.set_ledges(floors)
            assert fly(bit, wide, high) < 420 and bit.on in {one.name for one in floors}


def test_somebody_needing_you_brings_it_down_and_then_it_calls():
    bit = standing()
    assert bit.start_trick(WIDE, HIGH, "show")
    for _ in range(90):
        bit.advance(WIDE, HIGH, 1 / 60)
    bit.set_mood(1, 1)
    assert bit.action == "stunt" and fly(bit) < 150 and bit.action == "call"
    bit.start_trick(WIDE, HIGH, "loop")
    bit.advance(WIDE, HIGH, 1 / 60)
    bit.set_mood(1, 1)
    bit.call()
    bit.set_mood(1, 0)  # answered meanwhile
    fly(bit)
    assert bit.action != "call"


@pytest.fixture(autouse=True)
def steady_frames(monkeypatch):
    """pet.step() flies as far as the real clock went since the last frame: here each frame is FLY_MS after the last, so
    that a busy machine flies the same way."""
    frames = itertools.count()
    clock = types.SimpleNamespace(perf_counter=lambda: next(frames) * bitpet.FLY_MS / 1000, monotonic=time.monotonic)
    monkeypatch.setattr(bitpet, "time", clock)


# --- on the window --------------------------------------------------------------------------------------------------

def test_a_picture_turned_is_whole_and_takes_a_click_on_its_own_pixels(qapp):  # noqa: F811
    pose = standing().picture(ACCENT).pose
    upright = bitfine.Turned(pose, 1.0, 0.0).own
    for roll in (0.0, 45.0, 90.0, 180.0, -77.0):
        made = bitfine.Turned(pose, 1.0, roll, (), (1.5, 1, 1))
        box, size = made.own.boundingRect(), bitfine.TURNED
        assert made.pixmap.size() == QSize(size, size) and QRect(2, 2, size - 4, size - 4).contains(box)
        middle = (box.center().x() - size / 2, box.center().y() - size / 2)
        assert math.hypot(*middle) < 14
    flat = bitfine.Turned(pose, 1.0, 90.0).own.boundingRect()
    assert abs(flat.width() - upright.boundingRect().height()) <= 3 and abs(flat.height() - upright.boundingRect().width()) <= 3


def test_flying_in_the_window_it_has_more_frames_a_line_only_when_thrown_and_none_once_it_stands(qapp, stage):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    for thrown in (True, False):
        if thrown:
            pet.life.lift()
            pet.life.x, pet.life.y = 80.0, 120.0
            pet.draw()  # seen there before it is let go
            pet.life.fling(16.0, -2.0)
        else:
            assert pet.life.start_trick(*pet.room(), "loop", asked=True)
        pet.go()
        assert pet.ticker.interval() == bitpet.FLY_MS
        lines = longest = 0
        while pet.life.action in bitpet.FLYING:
            pet.step()
            trails = [trail for trail in pet.stage.glow.trails if trail[6] == 0.0]
            lines = max(lines, len(trails))
            longest = max(longest, sum(math.dist(trail[:2], trail[2:4]) for trail in trails))
            assert all(math.dist(a[2:4], b[:2]) < 1.5 for a, b in itertools.pairwise(trails))  # one line, no gaps
        assert (lines > 5 and longest < 520) if thrown else lines == 0, (lines, longest)
        settle(qapp, pet)
        assert pet.ticker.interval() == bitpet.FRAME_MS and "frames" not in running(pet) and pet.life.on is not None


@pytest.mark.parametrize("late", [(), (3, 7, 12, 20), (2, 3, 4)])
def test_a_late_frame_leaves_no_gap_in_the_line(qapp, stage, monkeypatch, late):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    now = [0.0]
    monkeypatch.setattr(bitpet.time, "perf_counter", lambda: now[0])
    pet.life.lift()
    pet.life.x, pet.life.y = 80.0, 120.0
    pet.draw()  # seen there before it is let go
    pet.life.fling(16.0, -2.0)
    longest = 0
    for frame in itertools.count():
        if pet.life.action not in bitpet.FLYING:
            break
        now[0] += 0.09 if frame in late else bitpet.FLY_MS / 1000
        pet.step()
        trails = [trail for trail in pet.stage.glow.trails if trail[6] == 0.0]
        longest = max(longest, sum(math.dist(trail[:2], trail[2:4]) for trail in trails))
        assert all(math.dist(a[2:4], b[:2]) < 1.5 for a, b in itertools.pairwise(trails)), frame
    assert 100 < longest < 520


def test_caught_in_flight_it_can_be_thrown_again(qapp, stage):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    pet.life.lift()
    pet.life.x, pet.life.y = 60.0, 120.0
    pet.life.fling(9.0, 0.0)
    for _ in range(12):
        pet.step()
    assert pet.life.flight is not None
    where = pet.stage.bit.mapToGlobal(own_pixel(pet.stage.bit))
    pet.press(where)
    assert not pet.ticker.isActive()  # it waits for what the hand does
    pet.drag(where + QPoint(40, 0))
    assert pet.life.action == "held" and pet.life.flight is None
    pet.release(where + QPoint(40, 0))
    settle(qapp, pet)
    assert pet.life.on is not None


def test_calm_or_no_motion_ends_a_flight_and_away_hides_it(qapp, stage):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    for change in (lambda: pet.set_way("calm"), lambda: pet.set_motion("off")):
        settle(qapp, pet)
        assert pet.life.start_trick(*pet.room(), "loop")
        pet.go()
        for _ in range(60):
            pet.step()
        change()
        assert pet.life.action not in bitpet.FLYING
        settle(qapp, pet)
        assert pet.life.on is not None and "frames" not in running(pet)
        assert not pet.command("trick")
        pet.set_way("pixels")
        pet.set_motion("full")


def test_no_trick_by_itself_while_it_talks_or_somebody_waits(qapp, stage):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    pet.hush()
    assert pet.tricks_now()
    pet.say("words", "#ffffff", 5.0)
    assert not pet.tricks_now()
    pet.hush()
    pet.set_mood(1, 1)
    assert not pet.tricks_now()
    pet.set_mood(1, 0)
    assert pet.tricks_now()


def made(what: str, host):
    """What may be open in the window, as the window makes it."""
    if what == "tour":
        return TourOverlay(host, "#e67850")
    if what == "update":
        return UpdateCard(host, "#e67850")
    if what in ("answer", "permit"):
        return (AnswerCard if what == "answer" else PermitCard)("#e67850", host.preview)
    if what == "dialog":
        return QDialog(host)
    cover = QWidget(host)
    cover.setObjectName("away-cover")
    return cover


@pytest.mark.parametrize("what", ("tour", "update", "answer", "permit", "away", "dialog"))
def test_no_trick_by_itself_while_something_is_open_to_read_or_answer(qapp, stage, what):  # noqa: F811
    host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    pet.hush()
    card = made(what, host)
    card.hide()
    assert pet.tricks_now()
    card.show()
    assert card.isVisible() and not pet.tricks_now()
    card.hide()
    assert pet.tricks_now()


@pytest.mark.parametrize("box", (QLineEdit, QPlainTextEdit, QTextEdit))
def test_no_trick_by_itself_while_you_write(qapp, stage, monkeypatch, box):  # noqa: F811
    host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    pet.hush()
    line = box(host.preview)
    monkeypatch.setattr(QApplication, "focusWidget", lambda: line)
    assert not pet.tricks_now()
    line.setReadOnly(True)
    assert pet.tricks_now()


def test_news_while_it_flies_waits_till_it_is_down(qapp, stage):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    assert pet.life.start_trick(*pet.room(), "show")
    pet.go()
    for _ in range(60):
        pet.step()
    pet.done(None, None, lambda: None, "a")
    pet.aim()
    assert pet.planned is not None and pet.aimer.isActive() and pet.life.action == "stunt"
    for _ in range(160):
        pet.step()
        if pet.life.action not in bitpet.FLYING:
            break
    pet.aim()
    assert pet.planned is None and pet.life.action in ("cheer", "dance", "spin")


def test_what_it_says_goes_softly_to_where_it_lands_and_waits_for_it_there(qapp, stage, monkeypatch):  # noqa: F811
    _host, pet, _ = stage(1500, 900)
    settle(qapp, pet)
    pet.life.lift()
    pet.life.x, pet.life.y = 60.0, 150.0
    pet.draw()
    pet.say("somebody needs you", "#ffffff", 60.0)
    clock = [bitspeech.time.monotonic() + 1.0]
    monkeypatch.setattr(bitspeech.time, "monotonic", lambda: clock[0])
    speech = pet.stage.speech
    pet.speak()
    pet.life.fling(20.0, -3.0)
    first = was = speech.stood.center()
    steps = []
    while pet.life.action in bitpet.FLYING:
        pet.step()
        pet.ticker.stop()
        clock[0] += 0.016
        speech.glide(clock[0])
        now = speech.stood.center()
        steps.append(math.dist(was.toTuple(), now.toTuple()))
        assert speech.ends.y() - speech.stood.bottom() < 40  # and no long tail after Bit
        was = now
    way = math.dist(first.toTuple(), was.toTuple())
    assert way > 300 and steps[0] < way * 0.03 and max(steps) < way * 0.07  # softly, not at once
    assert abs(speech.stood.center().x() - pet.at.center().x()) < speech.stood.width() / 2 + 20
    assert -20 < pet.at.top() - speech.stood.bottom() < 60


# --- its two ways of flying: on its jetpack, and in some of its own tricks on its staff ------------------------------


def test_one_in_five_of_its_own_tricks_is_on_its_staff_and_every_other_one_you_ask_for():
    bit, rides = standing(), 0
    for _ in range(600):
        assert bit.start_trick(WIDE, HIGH, "loop")
        rides += bit.mounted
        bit.put_on(bitpet.WINDOW_FLOOR, 0.5)
        bit.rest()
    assert 0.14 < rides / 600 < 0.26
    asked = []
    for _ in range(4):
        assert bit.start_trick(WIDE, HIGH, "loop", asked=True)
        asked.append(bit.mounted)
        bit.put_on(bitpet.WINDOW_FLOOR, 0.5)
        bit.rest()
    assert asked == [True, False, True, False]


def test_thrown_called_or_with_something_to_give_it_never_flies_on_its_staff(monkeypatch):
    monkeypatch.setattr(bitoften, "ON_STAFF", 1.0)
    ways = {"thrown": lambda bit: bit.fling(14.0, -14.0), "floating": lambda bit: bit.start_hover(WIDE, HIGH),
            "called": lambda bit: bit.start_hover(WIDE, HIGH, hold_frames=120), "giving": lambda bit: bit.small_trick(WIDE, HIGH, "figure8")}
    for name, way in ways.items():
        bit = standing()
        assert bit.start_trick(WIDE, HIGH, "loop") and bit.mounted
        for _ in range(60):
            bit.advance(WIDE, HIGH)
        assert bit.riding == 1.0, name
        bit = standing()
        way(bit)
        assert bit.action in ("fling", "stunt", "hover", "fall"), name
        for _ in range(90):
            bit.advance(WIDE, HIGH)
            assert not bit.mounted and bit.riding == 0.0 and bitfine.fine(bit.picture(ACCENT).pose).ride == 0.0, name


@pytest.mark.parametrize("trick", ["figure8", "loop", "cork", "dive", "cut", "barrel", "small"])
def test_its_staff_goes_under_it_round_and_back_into_its_hand_without_a_jump(trick):
    bit = standing()
    if trick == "small":
        assert bit.small_trick(WIDE, HIGH, "figure8")
        bit.ride(True)
    else:
        assert bit.start_trick(WIDE, HIGH, trick, asked=True) and bit.mounted
    was, rode, turned = None, False, set()
    for _ in range(1500):
        bit.advance(WIDE, HIGH, 1 / 60)
        pose = bit.picture(ACCENT).pose
        rode |= bit.riding == 1.0
        if bit.riding == 1.0:
            turned.add(bit.facing_to)
        ends = [end.toTuple() for end in bitfine.staff_ends(pose)]
        if was is not None:  # in its own picture, 128 wide: from one side to the other in no less than a dozen frames
            assert max(math.dist(a, b) for a, b in zip(was, ends, strict=True)) < 13, (trick, bit.action, bit.riding)
        was = ends
        if bit.action not in ("stunt", "hover") and bit.riding == 0:
            break
    assert rode and bit.riding == 0 and not bit.mounted and bit.on is not None
    if trick == "small":
        assert turned == {1, -1}


def test_its_fire_is_green_and_there_is_no_jetpack_while_it_rides(qapp):  # noqa: F811
    def colours(pose) -> tuple[int, int]:
        picture = bitpet.sprite(bitpet.bitart.Frame(pose, ()), jetpack=(1.0, 2, 1)).toImage()
        found = [picture.pixelColor(x, y) for x in range(0, picture.width(), 2) for y in range(picture.height() * 2 // 3, picture.height(), 2)]
        seen = [one for one in found if one.alpha() > 120]
        return (sum(one.green() > one.red() + 50 and one.green() > one.blue() for one in seen),
                sum(one.red() > one.blue() + 60 for one in seen))

    pose = bitfine.fine(bitpet.bitart.Pose())
    green, orange = colours(pose)
    assert green > 20 and orange == 0
    green, orange = colours(bitfine.replace(pose, ride=1.0))
    assert green > 0 and orange == 0


def test_a_frame_of_either_flight_is_drawn_in_a_few_thousandths_of_a_second(qapp):  # noqa: F811
    for ride in (0.0, 1.0):
        took = []
        for n in range(40):
            pose = bitfine.replace(bitfine.fine(bitpet.bitart.Pose()), ride=ride, side=math.cos(n / 6), lean=n / 4)
            begun = time.perf_counter()
            bitpet.sprite(bitpet.bitart.Frame(pose, ()), jetpack=(1.0, n, 1))
            took.append(time.perf_counter() - begun)
        assert sorted(took)[20] < 0.012, ride  # about 1 ms here; a busy machine is slower
