"""Bit in the window (desktop/bitpet.py): its life a frame at a time, wandering a whole area in two directions;
its pictures made once; its timers, which run only while it moves and are single shots while it stands still; the
window it lives on (Stage): a click only on its own pixels, dragged anywhere and wandering on from there, where it
was dropped kept; the news, which sends it to a card or a row (a call there, a card's picture carried to its new
place). Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import math
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPixmap, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QWidget

from tabmancer import bitmoves
from tabmancer.config import merge_json, read_json
from tabmancer.desktop import bitpet, look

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


def test_a_stroll_heads_for_a_place_across_and_down_the_area_and_ends_standing_still():
    bit = life(4)
    bit.x, bit.y = 60.0, 30.0
    while not bit.speed():
        bit.rest()
        bit.next_move(WIDE, HIGH)
    across, down = bit.heading
    assert math.isclose(math.hypot(across, down), 1.0)
    seen = set()
    for _ in range(bit.left):
        bit.advance(WIDE, HIGH)
        seen.add((round(bit.x), round(bit.y)))
        assert 0 <= bit.x <= WIDE and 0 <= bit.y <= HIGH
    assert len({x for x, _ in seen}) > 5 or len({y for _, y in seen}) > 5  # it went somewhere
    live_out(bit)
    assert bit.resting() and not bit.moving()
    first = bit.picture(ACCENT)
    assert bit.picture(ACCENT) == first  # still: the same picture, frame after frame


def test_a_stroll_turns_back_off_the_areas_edges_and_faces_the_way_it_goes():
    bit = life()
    bit.start("walk", 400)
    bit.x, bit.y, bit.heading = WIDE - 0.1, HIGH - 0.1, (0.6, 0.8)
    bit.advance(WIDE, HIGH)
    bit.advance(WIDE, HIGH)
    assert bit.heading[0] < 0 and bit.heading[1] < 0 and bit.direction == -1  # off the right and the bottom
    bit.x, bit.y, bit.heading = 0.1, 0.1, (-0.6, -0.8)
    bit.advance(WIDE, HIGH)
    bit.advance(WIDE, HIGH)
    assert bit.heading[0] > 0 and bit.heading[1] > 0 and bit.direction == 1
    bit.heading = (0.0, 1.0)  # straight down: facing as it was
    bit.advance(WIDE, HIGH)
    assert bit.direction == 1


def test_over_many_strolls_bit_wanders_all_of_the_area():
    """No fixed floor: a place picked anywhere each stroll, so in time Bit goes all over the area."""
    bit = life(7)
    xs, ys = [], []
    for _ in range(300):
        bit.next_move(WIDE, HIGH)
        live_out(bit)
        xs.append(bit.x)
        ys.append(bit.y)
    assert min(xs) < WIDE * 0.2 and max(xs) > WIDE * 0.8
    assert min(ys) < HIGH * 0.2 and max(ys) > HIGH * 0.8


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
        heights.append(bit.height)
    assert max(heights) > 0  # off the ground, and down again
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


def test_a_run_goes_straight_to_its_place_calls_there_and_stays_after():
    bit = life()
    bit.x, bit.y = 10.0, 50.0
    bit.run_to((100.0, 20.0), "call")
    assert bit.action == "hurry" and bit.speed() == bitpet.TRIP["hurry"] and bit.direction == 1
    frames, way = 0, math.dist((10.0, 50.0), (100.0, 20.0))
    while bit.goal is not None:
        bit.advance(WIDE, HIGH)
        frames += 1
    assert (bit.x, bit.y) == pytest.approx((100.0, 20.0)) and bit.action == "call"
    assert frames <= way / bitpet.TRIP["hurry"] + 1
    bit.waiting = 1
    live_out(bit)
    assert (bit.x, bit.y) == pytest.approx((100.0, 20.0))  # needed: it stays there, calling again
    bit.set_mood(0, 0)
    live_out(bit)
    assert (bit.x, bit.y) == pytest.approx((100.0, 20.0)) and bit.resting()  # no home: it wanders on from there
    bit.run_to((0.0, 20.0), "cheer")
    assert bit.direction == -1


def test_a_card_caught_is_carried_to_its_new_place_put_down_and_cheered_there():
    bit = life()
    bit.fetch((100.0, 40.0), (20.0, 5.0))
    seen = []
    for _ in range(3000):
        if not bit.moving():
            break
        bit.advance(WIDE, HIGH)
        pose = bit.picture(ACCENT).pose
        seen.append((bit.action, (round(bit.x, 1), round(bit.y, 1)), bit.holding(), pose.prop))
    order = [action for n, (action, *_) in enumerate(seen) if n == 0 or seen[n - 1][0] != action]
    assert order[:4] == ["hurry", "catch", "carry", "drop"] and order[4] in bitmoves.CHEERS
    assert order[-1] == bitpet.REST and (bit.x, bit.y) == pytest.approx((20.0, 5.0))
    assert {at for action, at, *_ in seen if action == "catch"} == {(100.0, 40.0)}
    assert {at for action, at, *_ in seen if action == "drop"} == {(20.0, 5.0)}
    assert all(held == (action in ("catch", "carry", "drop")) for action, _, held, _ in seen)
    assert all(prop is None for action, _, _, prop in seen if action == "carry")  # its hands hold the card, no box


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
    bit = life()
    bit.planned = True
    bit.set_mood(0, 1)
    bit.planned = False
    bit.run_to((100.0, 50.0), "call")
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


def test_another_move_calls_the_run_off_and_lets_the_cards_picture_go():
    bit = life()
    bit.fetch((100.0, 40.0), (20.0, 0.0))
    for _ in range(5):
        bit.advance(WIDE, HIGH)
    bit.click(0.0)
    assert bit.action == "jump" and bit.goal is None and bit.then == bitpet.REST and bit.to is None
    carrying = life()
    carrying.x, carrying.carrying = 100.0, True
    carrying.run_to((20.0, 10.0), "drop")
    assert carrying.action == "carry" and carrying.holding()
    carrying.set_mood(0, 1)  # a session needing you comes first
    assert carrying.action == "call" and not carrying.holding() and carrying.goal is None


def test_calm_runs_walking():
    bit = life()
    bit.calm = True
    bit.run_to((100.0, 0.0), "cheer")
    assert bit.action == "walk" and bit.speed() == bitpet.TRIP["walk"]


def test_held_in_the_hand_bit_tucks_its_legs_and_no_call_starts_till_it_is_put_down():
    bit = life()
    bit.run_to((100.0, 40.0), "call")
    bit.lift()
    assert bit.action == "held" and bit.goal is None and bit.moving() and not bit.speed()
    tucked = bit.picture(ACCENT).pose
    assert bit.set_mood(0, 1) and bit.action == "held"  # news, but no call in the hand
    x = bit.x
    for _ in range(30):
        bit.advance(WIDE, HIGH)
    assert bit.action == "held" and bit.x == x  # it goes only where the hand takes it
    bit.land()
    assert bit.resting() and bit.antenna_speed != 0 and bit.moving()  # the antenna wobbles on landing
    live_out(bit)
    assert bit.picture(ACCENT).pose != tucked


def test_a_still_bit_is_one_picture_made_once(qapp):
    sprites = bitpet.Sprites()
    bit = life()
    key, first = sprites.get(bit.picture(ACCENT))
    again_key, again = sprites.get(bit.picture(ACCENT))
    assert again_key == key and again is first and len(sprites.kept) == 1
    assert (first.width(), first.height()) == (bitpet.SPRITE_W, bitpet.SPRITE_H) == (66, 48)
    image = first.toImage()
    assert image.pixelColor(0, 0).alpha() == 0  # clear where nothing is drawn
    assert any(image.pixelColor(x, y).alpha() == 255 for x in range(66) for y in range(48))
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


def test_where_it_was_dropped_is_kept_as_fractions_and_anything_else_reads_as_home():
    assert bitpet.saved_place() == bitpet.HOME
    merge_json("config.json", pet="perch")  # View ▸ Bit's old choice: ignored
    assert bitpet.saved_place() == bitpet.HOME
    for bad in ([0.5], [0.5, 1.5], [-0.1, 0.5], ["0.5", 0.5], [True, 0.5], {"x": 0.5}, None, [0.1, 0.2, 0.3]):
        merge_json("config.json", bit_at=bad)
        assert bitpet.saved_place() == bitpet.HOME, bad
    assert bitpet.save_place(0.25, 1.7) and read_json("config.json")["bit_at"] == [0.25, 1.0]
    assert bitpet.saved_place() == (0.25, 1.0)
    assert read_json("config.json")["pet"] == "perch"  # left as it was


# --- on a window ---------------------------------------------------------------------------------------------


class Takes(QWidget):
    """What lies under Bit (a table, a top bar): the clicks it took."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.clicks = 0

    def mousePressEvent(self, event) -> None:
        self.clicks += 1


def area_of(host: QWidget) -> QRect:
    """The stand-in window's area: under a 40 px top bar, over a 40 px key bar (Bit's panel there)."""
    return QRect(0, 40, host.width(), host.height() - 80)


@pytest.fixture
def stage(qapp):
    """A window as the main window has it, stood in for: a top bar, a table filling the area under it, Bit's
    panel (its line) at the bottom; Bit on the window. Closed after the test."""
    made = []

    def make(width: int = 700, height: int = 400) -> tuple[QWidget, bitpet.Pet, Takes]:
        host = QWidget()
        host.resize(width, height)
        top = Takes(host)
        top.setGeometry(0, 0, width, 40)
        table = Takes(host)
        table.setGeometry(area_of(host))
        pet = bitpet.Pet(look.ACCENT, seed=3)
        pet.setParent(host)
        pet.setGeometry(0, height - 40, width, 40)
        pet.set_stage(bitpet.Stage(host, lambda: area_of(host), watched=(table,)))
        host.show()
        qapp.processEvents()
        made.append(host)
        return host, pet, table

    yield make
    for host in made:
        host.close()
        host.deleteLater()
    qapp.processEvents()


def running(pet: bitpet.Pet) -> set[str]:
    names = {pet.ticker: "frames", pet.blinker: "blink", pet.mover: "move", pet.caller: "call", pet.dozer: "doze",
             pet.breather: "breath"}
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
    assert pet.aimer.isActive() and pet.aimer.interval() == 0
    pet.aimer.stop()
    pet.aim()
    pet.ticker.stop()
    assert pet.planned is None


def test_bit_starts_at_the_areas_bottom_left_drawn_over_the_window_its_line_alone_in_its_panel(qapp, stage):
    host, pet, _ = stage()
    bit = pet.stage.bit
    area = area_of(host)
    assert bit.isVisible() and bit.parentWidget() is host and bit.geometry() == pet.at
    assert pet.at.left() == area.left() and pet.at.bottom() == area.bottom()  # HOME
    assert pet.line.geometry() == pet.rect()  # its words in its own panel
    kids = [kid for kid in host.children() if isinstance(kid, QWidget)]
    assert kids[-2:] == [bit, pet.stage.card]  # over everything else


def test_bit_starts_where_it_was_dropped_last(qapp, stage):
    merge_json("config.json", bit_at=[0.5, 0.25])
    host, pet, _ = stage()
    area = area_of(host)
    assert pet.at.left() == area.left() + round((area.width() - bitpet.SPRITE_W) * 0.5)
    assert pet.at.top() == area.top() + round((area.height() - bitpet.SPRITE_H) * 0.25)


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


def test_out_of_sight_nothing_runs_and_its_panel_closed_there_is_no_bit(qapp, stage):
    """Its panel closed, or the window minimised: every timer stops (closed: Bit gone from the window too); back
    in sight, they wait again."""
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.hide()
    qapp.processEvents()
    assert running(pet) == set() and not pet.stage.bit.isVisible() and pet.at.isNull()
    pet.show()
    qapp.processEvents()
    assert running(pet) == {"blink", "move", "doze"} and pet.stage.bit.isVisible()
    host.setWindowState(Qt.WindowState.WindowMinimized)
    qapp.processEvents()
    assert running(pet) == set()
    host.setWindowState(Qt.WindowState.WindowNoState)
    qapp.processEvents()
    assert running(pet) == {"blink", "move", "doze"}


def test_a_stroll_on_the_window_goes_anywhere_in_its_area(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    area = area_of(host)
    places = set()
    for _ in range(60):
        pet.stroll()
        settle(qapp, pet)
        assert area.contains(pet.at)
        places.add((pet.at.x() // 100, pet.at.y() // 60))
    assert len({x for x, _ in places}) >= 4 and len({y for _, y in places}) >= 3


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


def test_away_draws_no_bit_and_its_line_stays(qapp, stage):
    _, pet, _ = stage()
    settle(qapp, pet)
    pet.line.setText("hello")
    pet.set_way("away")
    assert pet.at.isNull() and not pet.stage.bit.isVisible() and running(pet) == set()
    assert pet.line.text() == "hello" and pet.line.geometry() == pet.rect()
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
    """Over the table, a click beside Bit's pixels (in its picture's box) goes to the table under it; one on them
    hops Bit. The card's picture it carries never takes one."""
    host, pet, table = stage()
    settle(qapp, pet)
    bit = pet.stage.bit
    beside = QPoint(0, 0)
    assert not bit.mask().contains(beside)
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, beside))
    assert table.clicks == 1 and pet.life.resting()  # through to what lies under it
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, own_pixel(bit)))
    assert table.clicks == 1 and pet.life.action == "jump"
    assert pet.stage.card.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_dragged_anywhere_bit_goes_with_the_mouse_held_and_put_down_wanders_on_from_there(qapp, stage):
    """Pressed on its pixels and moved past the drag distance: Bit lifted (no click), its place under the mouse as
    it was taken, never out of its area; let go, it stands there, the place kept as fractions of the area; a
    session needing you meanwhile: its call waits till it is down."""
    host, pet, table = stage()
    settle(qapp, pet)
    bit, area = pet.stage.bit, area_of(host)
    taken = bit.mapTo(host, own_pixel(bit))
    handle = host.windowHandle()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=taken)
    QTest.mouseMove(handle, taken + QPoint(1, 0))  # not yet a drag
    assert not pet.dragging and pet.life.resting()
    QTest.mouseMove(handle, taken + QPoint(250, -120))
    assert pet.dragging and pet.life.action == "held" and running(pet) <= {"frames"}
    offset = taken - QRect(QPoint(area.left(), area.bottom() - bitpet.SPRITE_H + 1), QSize(1, 1)).topLeft()
    assert pet.at.topLeft() == taken + QPoint(250, -120) - offset  # where the mouse has it
    pet.set_mood(0, 1)
    assert pet.life.action == "held"  # no call in the hand
    QTest.mouseMove(handle, QPoint(-500, -500))  # past the area's top left: held in it
    assert pet.at.topLeft() == area.topLeft()
    QTest.mouseMove(handle, QPoint(400, 200))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=QPoint(400, 200))
    assert not pet.dragging and pet.hand is None and table.clicks == 0
    assert pet.at.topLeft() == QPoint(400, 200) - offset
    saved = read_json("config.json")["bit_at"]
    wide, high = area.width() - bitpet.SPRITE_W, area.height() - bitpet.SPRITE_H
    assert saved == [round((pet.at.x() - area.x()) / wide, 4), round((pet.at.y() - area.y()) / high, 4)]
    assert pet.life.action != "held"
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
    assert pet.life.action == "jump" and (read_json("config.json") or {}).get("bit_at") is None


def test_with_motion_off_bit_can_still_be_dragged(qapp, stage):
    host, pet, _ = stage()
    pet.set_motion("off")
    bit = pet.stage.bit
    at = bit.mapTo(host, own_pixel(bit))
    QTest.mousePress(host.windowHandle(), Qt.MouseButton.LeftButton, pos=at)
    QTest.mouseMove(host.windowHandle(), at + QPoint(200, -100))
    QTest.mouseRelease(host.windowHandle(), Qt.MouseButton.LeftButton, pos=at + QPoint(200, -100))
    assert bit.geometry().topLeft() == pet.at.topLeft() and pet.at.x() > 150
    assert running(pet) == set() and pet.life.resting() and read_json("config.json")["bit_at"][0] > 0


def test_a_window_resized_keeps_bit_as_far_across_and_down_it(qapp, stage):
    merge_json("config.json", bit_at=[0.5, 0.5])
    host, pet, _ = stage()
    settle(qapp, pet)
    host.resize(1000, 600)
    qapp.processEvents()
    QTest.qWait(5)
    qapp.processEvents()
    area = area_of(host)
    assert abs(pet.at.x() - (area.x() + (area.width() - bitpet.SPRITE_W) / 2)) <= 1
    assert abs(pet.at.y() - (area.y() + (area.height() - bitpet.SPRITE_H) / 2)) <= 1
    host.resize(300, 200)
    qapp.processEvents()
    QTest.qWait(5)
    qapp.processEvents()
    assert area_of(host).contains(pet.at)


def place(host: QWidget, x: int, y: int, w: int = 300, h: int = 24) -> QRect:
    """A card or row on the screen, at x, y in the window."""
    return QRect(screen(host, x, y), QSize(w, h))


def play_till(pet: bitpet.Pet, *actions: str, most: int = 2000) -> None:
    for _ in range(most):
        if pet.life.action in actions:
            return
        pet.step()
        pet.ticker.stop()
    raise AssertionError(f"never {actions}: {pet.life.action}")


def test_needing_you_bit_walks_to_the_row_and_calls_standing_on_its_top_edge_at_its_right_end(qapp, stage):
    """The row's top edge under Bit's feet, Bit's right side EDGE in from the row's right end: the row itself
    stays readable."""
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.needs_you(lambda: place(host, 100, 200))
    assert pet.life.planned and pet.life.resting()  # aimed on the next turn
    pet.set_mood(0, 1)
    assert pet.life.resting()  # planned: no call where it stands first
    aimed(qapp, pet)
    assert pet.life.then == "call"
    play_till(pet, "call")
    bit = pet.stage.bit.geometry()
    assert bit.bottom() + 1 == 200 and bit.right() + 1 == 400 - bitpet.EDGE
    for _ in range(bitpet.CALL_FOR + 5):
        pet.step()
        pet.ticker.stop()
    assert pet.stage.bit.geometry() == bit  # it stays there


def test_a_row_at_the_areas_top_or_out_of_it(qapp, stage):
    """A row right under the top bar: Bit held in its area, over the row. A place out of the area, or none (out
    of sight): a call where Bit stands."""
    host, pet, _ = stage()
    settle(qapp, pet)
    pet.set_mood(0, 1)
    settle(qapp, pet)
    pet.needs_you(lambda: place(host, 100, 45))
    aimed(qapp, pet)
    play_till(pet, "call")
    assert pet.at.top() == area_of(host).top()
    at = pet.at
    for where in (lambda: place(host, 100, 380), lambda: None):
        pet.life.rest()
        pet.needs_you(where)
        aimed(qapp, pet)
        assert pet.life.action == "call" and pet.life.goal is None and pet.at == at


def test_done_with_a_card_gone_to_another_lane_the_picture_comes_up_into_bits_hands_and_goes_down_at_its_new_place(
        qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)
    card = QPixmap(200, 80)
    card.fill(QColor("#2e8b57"))
    pet.done(place(host, 400, 150, 200), card, lambda: place(host, 50, 300, 200))
    aimed(qapp, pet)
    shown, seen, painted = pet.stage.card, [], None
    for _ in range(2000):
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
    assert catch and all(feet == (600 - bitpet.EDGE, 150) for action, feet, *_ in seen if action == "catch")
    assert catch[0][0].top() > catch[-1][0].top() and catch[0][1] < catch[-1][1] == 1.0  # up into its hands
    assert any(action == "carry" for action, *_ in seen) and painted == "#2e8b57"  # in front of Bit
    drop = [(spot, clear) for action, _, spot, clear in seen if action == "drop"]
    assert all(feet == (250 - bitpet.EDGE, 300) for action, feet, *_ in seen if action == "drop")
    assert drop[0][0].top() < drop[-1][0].top() and drop[0][1] > drop[-1][1]  # down at its new place
    assert pet.carried is None and not shown.isVisible()
    assert all(spot is None or host.childAt(spot.center()) is not shown for _, _, spot, _ in seen)


def test_done_with_no_card_to_carry_bit_walks_to_it_and_cheers_and_out_of_sight_cheers_where_it_stands(qapp, stage):
    """The Table (no card's picture), a card that stayed in its lane, or where it was not in sight: Bit walks to
    where the session is now and cheers. Nowhere in sight: a cheer in place."""
    host, pet, _ = stage()
    settle(qapp, pet)
    card = QPixmap(200, 80)
    for at, picture in ((None, None), (place(host, 400, 150), None),  # the Table: where it was, but no card
                        (place(host, 100, 200), card), (place(host, 101, 201), card)):
        pet.life.rest()
        pet.life.x = pet.life.y = 0.0  # off where it goes
        pet.done(at, picture, lambda: place(host, 100, 200))
        aimed(qapp, pet)
        assert pet.carried is None and pet.life.then == "cheer" and pet.life.goal is not None
        play_till(pet, *bitmoves.CHEERS)
        assert pet.at.bottom() + 1 == 200 and pet.at.right() + 1 == 400 - bitpet.EDGE
    at = pet.at
    pet.life.rest()
    pet.done(None, None, lambda: None)
    aimed(qapp, pet)
    assert pet.life.action in bitmoves.CHEERS and pet.life.goal is None and pet.at == at


def test_the_news_out_of_sight_away_still_or_in_the_hand_plans_no_run(qapp, stage):
    host, pet, _ = stage()
    settle(qapp, pet)

    def told() -> bool:
        pet.needs_you(lambda: place(host, 100, 200))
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
        qapp.processEvents()
        team.raise_()
        qapp.processEvents()
        seen: list[bool] = []
        sessions.visibilityChanged.connect(seen.append)
        sessions.raise_()
        qapp.processEvents()
        assert seen[-1:] == [True]  # its tab to the front
        assert [kid for kid in host.children() if isinstance(kid, QWidget)][-2:] == [stage.bit, stage.card]  # then Bit
        moved = []
        stage.moved.connect(lambda: moved.append(1))
        host.resize(600, 450)  # the window resized: drawn again, once the layout settled
        QTimer.singleShot(0, lambda: None)
        qapp.processEvents()
        assert moved
    finally:
        host.close()
        host.deleteLater()
        qapp.processEvents()
