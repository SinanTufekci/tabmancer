"""Bit in the window (desktop/bitpet.py): its life a frame at a time, its pictures made once, and its floor's
timers, which run only while it moves and are single shots while it stands still; the board's news on its floor
(a run under a card's lane, a call there; a card's picture carried to its lane). Skipped without the desktop
extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPixmap, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QVBoxLayout, QWidget

from tabmancer import bitmoves
from tabmancer.config import merge_json, read_json
from tabmancer.desktop import bitpet, look

look.fonts_for_offscreen()
ACCENT = bitpet.rgb(look.ACCENT)
SPAN = 40.0  # octant pixels of floor Bit strolls in...
FLOOR = 120.0  # ...and of its whole floor, which a run goes along


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def life(seed: int = 1) -> bitpet.Life:
    return bitpet.Life(random.Random(seed))


def live_out(bit: bitpet.Life, most: int = 2000, floor: float | None = None) -> int:
    """Frames till Bit stands still again (each drawn, as the floor does)."""
    for n in range(most):
        if not bit.moving():
            return n
        bit.advance(SPAN, floor)
        bit.picture(ACCENT)
    raise AssertionError(f"still moving after {most} frames: {bit.action}")


def test_a_stroll_goes_along_the_floor_and_ends_standing_still():
    bit = life()
    bit.start("walk", 60)
    bit.direction = 1
    seen = set()
    for _ in range(60):
        bit.advance(SPAN)
        seen.add(round(bit.x))
        assert 0 <= bit.x <= SPAN
    assert len(seen) > 10  # it went somewhere
    live_out(bit)
    assert bit.resting() and not bit.moving()
    first = bit.picture(ACCENT)
    assert bit.picture(ACCENT) == first  # still: the same picture, frame after frame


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


def test_calm_never_leaves_the_floor_and_moves_as_bitmoves_calm_says():
    bit = life()
    bit.calm = True
    bit.click(0.0)
    assert bit.action == bitmoves.CALM["jump"]
    for _ in range(40):
        bit.advance(SPAN)
        assert bit.height == 0
    bit.start("cheer", 40)
    assert bit.action == bitmoves.CALM["cheer"]


def test_three_quick_clicks_make_bit_dizzy_and_one_hops():
    bit = life()
    bit.click(0.0)
    assert bit.action == "jump"
    heights = []
    for _ in range(20):
        bit.advance(SPAN)
        heights.append(bit.height)
    assert max(heights) > 0  # off the floor, and down again
    bit.click(10.0)
    bit.click(10.5)
    bit.click(11.0)
    assert bit.action == "dizzy"


def test_quiet_bit_yawns_nods_off_and_sleeps_still_till_a_click_wakes_it():
    bit = life()
    bit.doze()
    actions = []
    for _ in range(400):
        bit.advance(SPAN)
        bit.picture(ACCENT)
        actions.append(bit.action)
        if bit.action == "sleep" and not bit.moving():
            break
    assert "yawn" in actions and "nod" in actions and bit.action == "sleep" and not bit.moving()
    bit.click(0.0)
    assert bit.action == "wake" and bit.moving()


def test_a_run_goes_along_the_whole_floor_to_its_place_and_back_home_once_nobody_needs_you():
    bit = life()
    bit.run_to(100.0, "call")
    assert bit.action == "hurry" and bit.speed() == bitpet.TRIP["hurry"]
    frames = 0
    while bit.goal is not None:
        bit.advance(SPAN, FLOOR)
        frames += 1
    assert bit.x == 100.0 and bit.action == "call" and frames <= 100 / bitpet.TRIP["hurry"] + 1
    bit.waiting = 1
    live_out(bit, floor=FLOOR)
    assert bit.x == 100.0  # needed: it stays under the lane, calling again there
    bit.set_mood(0, 0)
    bit.homeward(SPAN)
    live_out(bit, floor=FLOOR)
    assert bit.x <= SPAN and bit.resting()


def test_a_card_caught_is_carried_to_its_lane_put_down_and_cheered_then_bit_walks_home():
    bit = life()
    bit.fetch(100.0, 70.0)  # both past its stroll (SPAN): home again after
    seen = []
    for _ in range(3000):
        if not bit.moving():
            break
        bit.advance(SPAN, FLOOR)
        pose = bit.picture(ACCENT).pose
        seen.append((bit.action, round(bit.x, 1), bit.holding(), pose.prop))
    order = [action for n, (action, *_) in enumerate(seen) if n == 0 or seen[n - 1][0] != action]
    assert order[:4] == ["hurry", "catch", "carry", "drop"] and order[4] in bitmoves.CHEERS
    assert order[-2:] == ["walk", bitpet.REST] and bit.x <= SPAN
    assert {x for action, x, *_ in seen if action == "catch"} == {100.0}
    assert {x for action, x, *_ in seen if action == "drop"} == {70.0}
    assert all(held == (action in ("catch", "carry", "drop")) for action, _, held, _ in seen)
    assert all(prop is None for action, _, _, prop in seen if action == "carry")  # its hands hold the card, no box


def test_a_planned_run_keeps_the_call_for_where_it_goes():
    bit = life()
    bit.planned = True
    bit.set_mood(0, 1)
    assert bit.resting()  # no call at home first
    bit.planned = False
    bit.set_mood(0, 0)
    bit.set_mood(0, 1)
    assert bit.action == "call"


def test_a_run_to_call_is_off_once_nobody_needs_you_any_more():
    """The session answered while Bit ran to call there: no call where it gets to; it stands (its floor then
    sends it home)."""
    bit = life()
    bit.planned = True
    bit.set_mood(0, 1)
    bit.planned = False
    bit.run_to(100.0, "call")
    for _ in range(5):
        bit.advance(SPAN, FLOOR)
    assert bit.action == "hurry" and bit.then == "call"
    bit.set_mood(0, 0)
    assert bit.goal is None and bit.then == bitpet.REST and bit.resting()
    seen = set()
    for _ in range(500):
        bit.advance(SPAN, FLOOR)
        seen.add(bit.action)
    assert "call" not in seen


def test_another_move_calls_the_run_off_and_lets_the_cards_picture_go():
    bit = life()
    bit.fetch(100.0, 20.0)
    for _ in range(5):
        bit.advance(SPAN, FLOOR)
    bit.click(0.0)
    assert bit.action == "jump" and bit.goal is None and bit.then == bitpet.REST and bit.to is None
    carrying = life()
    carrying.x, carrying.carrying = 100.0, True
    carrying.run_to(20.0, "drop")
    assert carrying.action == "carry" and carrying.holding()
    carrying.set_mood(0, 1)  # a session needing you comes first
    assert carrying.action == "call" and not carrying.holding() and carrying.goal is None


def test_calm_runs_walking():
    bit = life()
    bit.calm = True
    bit.run_to(100.0, "cheer")
    assert bit.action == "walk" and bit.speed() == bitpet.TRIP["walk"]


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


@pytest.fixture
def floor(qapp):
    """The floor in a window of its own, as wide as a Bit panel; closed after the test."""
    made = []

    def make(width: int = 600, **kwargs) -> tuple[QWidget, bitpet.Pet]:
        host = QWidget()
        box = QVBoxLayout(host)
        box.setContentsMargins(0, 0, 0, 0)
        pet = bitpet.Pet(look.ACCENT, seed=3, **kwargs)
        box.addWidget(pet)
        host.resize(width, 60)
        host.show()
        qapp.processEvents()
        made.append(host)
        return host, pet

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
    for _ in range(2000):
        if not pet.ticker.isActive():
            return
        pet.step()
    raise AssertionError("still moving")


def test_standing_still_only_single_shot_timers_run(qapp, floor):
    """No frame timer while nothing moves: the next blink, move and doze wait as single shots."""
    _, pet = floor()
    settle(qapp, pet)
    assert running(pet) == {"blink", "move", "doze"}
    assert all(timer.isSingleShot() for timer in (pet.blinker, pet.mover, pet.dozer))
    pet.blink()
    assert "frames" in running(pet)  # a blink: a few frames...
    settle(qapp, pet)
    assert "frames" not in running(pet)  # ...and still again


def test_out_of_sight_nothing_runs(qapp, floor):
    """Its panel closed, or the window minimised: every timer stops; back in sight, they wait again."""
    host, pet = floor()
    settle(qapp, pet)
    pet.hide()
    qapp.processEvents()
    assert running(pet) == set()
    pet.show()
    qapp.processEvents()
    assert running(pet) == {"blink", "move", "doze"}
    host.setWindowState(Qt.WindowState.WindowMinimized)
    qapp.processEvents()
    assert running(pet) == set()
    host.setWindowState(Qt.WindowState.WindowNoState)
    qapp.processEvents()
    assert running(pet) == {"blink", "move", "doze"}


def test_a_session_needing_you_brings_a_call_and_a_call_again_till_none_does(qapp, floor):
    _, pet = floor()
    settle(qapp, pet)
    pet.set_mood(0, 1)
    assert pet.life.action == "call" and "frames" in running(pet)
    settle(qapp, pet)
    assert running(pet) == {"blink", "call"}  # the next call waits; no stroll, no doze while you are needed
    pet.set_mood(0, 0)
    settle(qapp, pet)
    assert running(pet) == {"blink", "move", "doze"}


def test_away_draws_no_bit_and_its_line_takes_the_floor(qapp, floor):
    _, pet = floor()
    settle(qapp, pet)
    assert not pet.at.isNull() and pet.line.x() == bitpet.SPRITE_W + bitpet.GAP
    pet.set_way("away")
    assert pet.at.isNull() and pet.pixmap is None and running(pet) == set()
    assert pet.line.x() == 0 and pet.line.width() == pet.width()
    pet.set_mood(0, 1)  # no call: nothing to show it
    assert running(pet) == set()
    pet.set_way("pixels")
    assert not pet.at.isNull() and pet.line.x() == bitpet.SPRITE_W + bitpet.GAP


def test_no_motion_holds_a_pose_for_the_news_and_runs_no_timer(qapp, floor):
    """View ▸ Reduce motion: off. A session needing you: a still call (arms up, eyes wide); none: standing."""
    _, pet = floor()
    settle(qapp, pet)
    standing = pet.shown
    pet.set_motion("off")
    assert running(pet) == set() and pet.shown == standing
    pet.set_mood(0, 1)
    assert running(pet) == set() and pet.shown != standing and pet.life.beat == bitpet.CALL_HELD
    pet.set_mood(0, 0)
    assert running(pet) == set() and pet.shown == standing
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=pet.at.center())
    assert running(pet) == set()  # a click: no hop either


def test_a_click_on_bit_hops_and_one_beside_it_does_nothing(qapp, floor):
    _, pet = floor()
    settle(qapp, pet)
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=pet.at.topRight() + QPoint(40, 20))
    assert "frames" not in running(pet)
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=pet.at.center())
    assert pet.life.action == "jump" and "frames" in running(pet)


def test_the_line_goes_along_beside_bit_as_wide_wherever_it_strolls(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    home, wide = pet.line.x(), pet.line.width()
    assert pet.roam() == bitpet.ROAM and wide == 600 - bitpet.SPRITE_W - bitpet.GAP - bitpet.ROAM
    pet.life.x = pet.span()
    pet.draw()
    assert pet.line.x() == home + bitpet.ROAM and pet.line.width() == wide
    assert pet.line.geometry().right() < pet.width()


def test_a_narrow_floor_keeps_the_line_readable_and_bit_looks_about_instead(qapp, floor):
    _, pet = floor(bitpet.SPRITE_W + bitpet.GAP + bitpet.LEAST_LINE)
    assert pet.roam() == 0 and pet.span() == 0
    pet.life.rng = random.Random(0)
    for _ in range(30):
        pet.life.next_move(pet.span())
        assert not pet.life.speed()  # no stroll where there is no room
        pet.life.rest()


def screen_x(pet: bitpet.Pet, x: int) -> int:
    """A place on the screen above x on Bit's floor."""
    return pet.mapToGlobal(QPoint(x, 0)).x()


def aimed(qapp, pet: bitpet.Pet) -> None:
    """The event loop's next turn: the run planned for the news aimed."""
    QTest.qWait(5)
    qapp.processEvents()
    assert pet.planned is None and not pet.aimer.isActive()


def test_needing_you_bit_runs_under_the_cards_lane_and_calls_there_till_nobody_does(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    pet.needs_you(lambda: screen_x(pet, 400))
    pet.set_mood(0, 1)  # the reading after the news: no call at home first
    assert pet.life.action != "call"
    aimed(qapp, pet)
    assert pet.life.then == "call" and pet.life.action == "hurry"
    for _ in range(500):
        if pet.life.action == "call":
            break
        pet.step()
    assert pet.life.action == "call" and abs(pet.at.center().x() - 400) <= 2  # its middle under the lane's
    settle(qapp, pet)
    assert pet.life.out(pet.span()) and running(pet) == {"blink", "call"}  # it stays there, calling again
    pet.set_mood(0, 0)
    settle(qapp, pet)
    assert not pet.life.out(pet.span()) and running(pet) == {"blink", "move", "doze"}


def test_needing_you_answered_on_the_way_bit_walks_home_without_a_call(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    pet.needs_you(lambda: screen_x(pet, 550))
    pet.set_mood(0, 1)
    aimed(qapp, pet)
    for _ in range(30):
        pet.step()
    assert pet.life.then == "call" and pet.life.out(pet.span())
    pet.set_mood(0, 0)  # answered before Bit got there
    assert pet.life.action == "walk" and pet.life.goal is not None and pet.life.goal <= pet.span()
    seen = set()
    for _ in range(2000):
        if not pet.ticker.isActive():
            break
        pet.step()
        seen.add(pet.life.action)
    assert "call" not in seen and not pet.life.out(pet.span())


def test_needing_you_and_done_in_one_reading_bit_runs_to_call_whichever_came_last(qapp, floor):
    """One session needing you, another done, told in the same reading: the call goes first (its run and call
    under that lane), never lost to the done's cheer; the done's card stays put, unfetched."""
    card = QPixmap(200, 80)
    card.fill(QColor("#2e8b57"))
    for last in ("cheer", "call"):
        _, pet = floor(600)
        settle(qapp, pet)

        def call(pet=pet) -> None:
            pet.needs_you(lambda: screen_x(pet, 400))

        def cheer(pet=pet) -> None:
            pet.done(screen_x(pet, 500), card, lambda: screen_x(pet, 150))

        for news in ((call, cheer) if last == "cheer" else (cheer, call)):
            news()
        pet.set_mood(0, 1)
        aimed(qapp, pet)
        assert pet.life.then == "call" and pet.life.goal == pet.floor_x(screen_x(pet, 400)), last
        assert pet.carried is None and pet.life.to is None, last


def test_needing_you_out_of_sight_of_the_board_bit_calls_where_it_stands(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    x = pet.life.x
    pet.needs_you(lambda: None)
    aimed(qapp, pet)
    assert pet.life.action == "call" and pet.life.x == x


def test_done_bit_catches_the_cards_picture_carries_it_to_its_lane_and_puts_it_down(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    card = QPixmap(200, 80)
    card.fill(QColor("#2e8b57"))
    pet.done(screen_x(pet, 450), card, lambda: screen_x(pet, 150))
    aimed(qapp, pet)
    assert pet.carried is not None and (pet.carried.width(), pet.carried.height()) == (40, 16)  # its shape kept
    seen, painted = [], None
    for _ in range(1000):
        pet.step()
        seen.append((pet.life.action, pet.at.center().x(), pet.held))
        if pet.life.action == "carry" and painted is None:
            place = pet.held[0]
            painted = pet.grab().toImage().pixelColor(place.center()).name()
        if pet.life.action in bitmoves.CHEERS:
            break
    catch = [held for action, x, held in seen if action == "catch"]
    assert catch and all(abs(x - 450) <= 2 for action, x, _ in seen if action == "catch")
    assert catch[0][0].bottom() < catch[-1][0].bottom() and catch[0][1] < catch[-1][1] == 1.0  # it drops in
    carry = [(x, held) for action, x, held in seen if action == "carry"]
    assert carry and all(abs(held[0].center().x() - x) <= 4 and held[1] == 1.0 for x, held in carry)
    assert painted == "#2e8b57"  # drawn in front of Bit
    drop = [held for action, x, held in seen if action == "drop"]
    assert all(abs(x - 150) <= 2 for action, x, _ in seen if action == "drop")
    assert drop[0][1] > drop[-1][1] and drop[0][0].top() > drop[-1][0].top()  # it goes up into its lane
    assert pet.carried is None and pet.held is None  # put down
    settle(qapp, pet)
    assert not pet.life.out(pet.span())  # home again


def test_done_a_card_staying_put_gets_a_cheer_under_it_and_one_out_of_sight_where_bit_stands(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    card = QPixmap(200, 80)
    pet.done(screen_x(pet, 450), card, lambda: screen_x(pet, 451))
    aimed(qapp, pet)
    assert pet.carried is None and pet.life.then == "cheer" and pet.life.action == "hurry"
    settle(qapp, pet)
    x = pet.life.x
    pet.done(None, None, lambda: None)
    aimed(qapp, pet)
    assert pet.life.action in bitmoves.CHEERS and pet.life.x == x


def test_the_news_out_of_sight_away_or_still_plans_no_run(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    for hide, back in ((pet.hide, pet.show), (lambda: pet.set_way("away"), lambda: pet.set_way("pixels")),
                       (lambda: pet.set_motion("off"), lambda: pet.set_motion("full"))):
        hide()
        qapp.processEvents()
        pet.needs_you(lambda: screen_x(pet, 400))
        assert pet.planned is None and not pet.aimer.isActive() and not pet.life.planned
        back()
        qapp.processEvents()


def test_a_click_on_bit_out_under_a_lane_brings_it_back_home(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    pet.life.x = pet.floor()
    pet.draw()
    QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=pet.at.center())
    assert pet.life.action == "walk" and pet.life.goal is not None and pet.life.goal <= pet.span()
    settle(qapp, pet)
    assert not pet.life.out(pet.span())


def test_out_on_a_run_the_line_keeps_clear_of_bit_else_bit_goes_see_through_behind_it(qapp, floor):
    _, pet = floor(600)
    settle(qapp, pet)
    pet.line.setText("Done!")
    pet.life.x = pet.floor()
    pet.draw()  # at the far end: the words to its left
    assert pet.line.x() + pet.words_width(pet.line.width()) <= pet.at.x() - bitpet.GAP and not pet.ghost
    pet.life.x = (pet.span() + pet.floor()) / 2
    pet.draw()  # halfway: the words fit to its right
    assert pet.line.x() == pet.at.x() + bitpet.SPRITE_W + bitpet.GAP and not pet.ghost
    pet.line.setText("a long note that wraps " * 10)  # fits on neither side: where it stood, Bit behind it
    assert pet.line.x() == pet.roam() + bitpet.SPRITE_W + bitpet.GAP and pet.ghost
    pet.life.x = 0
    pet.draw()
    assert pet.line.x() == bitpet.SPRITE_W + bitpet.GAP and not pet.ghost


def test_b_choice_is_the_terminals_mascot_setting(qapp):
    assert bitpet.saved_way() == "pixels"  # none saved: lively
    for saved, way in (("blocks", "pixels"), ("pixels", "pixels"), ("calm", "calm"), ("away", "away"),
                       (False, "away")):
        merge_json("config.json", mascot=saved)
        assert bitpet.saved_way() == way
    assert [bitpet.next_way(w) for w in bitpet.WAYS] == ["calm", "away", "pixels"]
    assert bitpet.save_way("calm") and read_json("config.json")["mascot"] == "calm"


# --- B3: perched on the lane tops ----------------------------------------------------------------------------


def on_edge(bit: bitpet.Life, low: float = 30.0) -> bitpet.Life:
    """Perched, a session needing you, Bit's run to call over its lane at an end: it hops down onto the card's
    top edge (low pixels below the lane tops)."""
    bit.planned = True
    bit.set_mood(0, 1)  # the run planned: no call at home first
    bit.planned = False
    bit.edge = low
    bit.run_to(bit.x, "call")  # there already
    return bit


def test_perched_a_call_hops_down_onto_its_cards_top_edge_calls_once_there_and_hops_back_up():
    """The card's words under Bit hidden no longer than a call lasts: a hop down, one call, a hop up."""
    bit = life()
    bit.planned = True
    bit.set_mood(0, 1)
    bit.planned = False
    bit.edge = 30.0
    bit.run_to(60.0, "call")
    assert bit.action == "hurry" and bit.edge == 30.0  # kept along the run
    seen = []
    for _ in range(1000):
        bit.advance(SPAN, FLOOR)
        bit.picture(ACCENT)
        seen.append((bit.action, bit.low, bit.lifted()))
        if bit.resting() and any(action == "call" for action, *_ in seen):
            break
    order = [action for n, (action, *_) in enumerate(seen) if n == 0 or seen[n - 1][0] != action]
    assert order == ["hurry", "hop", "call", "hop", bitpet.REST] and abs(bit.x - 60.0) < 1e-6 and bit.edge is None
    assert {low for action, low, _ in seen if action == "call"} == {30.0}
    assert max(low for _, low, _ in seen) == 30.0 and bit.low == 0.0 and bit.calls == 1
    assert any(lifted < low for action, low, lifted in seen if action == "hop")  # up on an arc on the way
    assert sum(1 for _, low, _ in seen if low > 0) <= bitpet.CALL_FOR + 2 * bitpet.HOP


def test_perched_a_click_or_nobody_needing_you_hops_bit_back_up_and_any_other_move_stands_it_on_the_tops():
    def called(bit: bitpet.Life) -> bitpet.Life:
        for _ in range(bitpet.HOP + 2):
            bit.advance(SPAN, FLOOR)
        assert bit.action == "call" and bit.low == 30.0
        return bit

    clicked = called(on_edge(life()))
    clicked.click(0.0)
    assert clicked.action == "hop" and (clicked.hop_from, clicked.hop_to) == (30.0, 0.0)
    live_out(clicked)
    assert clicked.low == 0.0 and clicked.resting() and clicked.calls == 0  # the call cut short
    nobody = called(on_edge(life()))
    nobody.set_mood(0, 0)
    assert nobody.action == "hop" and nobody.hop_to == 0.0
    live_out(nobody)
    assert nobody.low == 0.0 and nobody.resting()
    going = on_edge(life())
    for _ in range(bitpet.HOP // 2):
        going.advance(SPAN, FLOOR)
    going.set_mood(0, 0)  # on its way down: no call there, back up
    actions = set()
    for _ in range(100):
        going.advance(SPAN, FLOOR)
        actions.add(going.action)
    assert "call" not in actions and going.low == 0.0 and going.resting()
    halfway = on_edge(life())
    for _ in range(3):
        halfway.advance(SPAN, FLOOR)
    halfway.click(0.0)  # a click on the way down: back up from where it is
    assert halfway.action == "hop" and 0.0 < halfway.hop_from < 30.0 and halfway.hop_to == 0.0
    other = called(on_edge(life()))
    other.start("wave", 10)
    assert other.low == 0.0 and other.lifted() == 0.0


def test_calm_bit_perched_calls_from_the_lane_tops_without_a_hop():
    bit = life()
    bit.calm = True
    on_edge(bit)
    assert bit.action == "call" and bit.low == 0.0 and bit.edge is None
    for _ in range(bitpet.CALL_FOR + 5):
        bit.advance(SPAN, FLOOR)
        assert bit.action != "hop" and bit.lifted() == 0.0


class Takes(QWidget):
    """What lies under perched Bit (a panel's title bar, a card): the clicks it took."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.clicks = 0

    def mousePressEvent(self, event) -> None:
        self.clicks += 1


@pytest.fixture
def perched(qapp):
    """A window as the main window has it, stood in for: a title bar, a board whose lane tops are 100 px down
    (40 to 600 across) with a card filling it, Bit's floor at the bottom; Bit perched on the tops. Closed after
    the test."""
    made = []

    def make() -> tuple[QWidget, bitpet.Pet, QWidget, Takes, Takes]:
        host = QWidget()
        host.resize(700, 320)
        title = Takes(host)
        title.setGeometry(0, 40, 700, 60)
        board = QWidget(host)
        board.setGeometry(40, 100, 560, 160)
        card = Takes(board)
        card.setGeometry(0, 0, 560, 160)
        pet = bitpet.Pet(look.ACCENT, seed=3)
        pet.setParent(host)
        pet.setGeometry(0, 260, 700, 60)

        def tops() -> QRect | None:
            return QRect(board.mapToGlobal(QPoint(0, 0)), QSize(board.width(), 1)) if board.isVisible() else None

        pet.set_perch(bitpet.Perch(host, tops, watched=(board,)))
        host.show()
        qapp.processEvents()
        pet.set_stage("perch")
        made.append(host)
        return host, pet, board, title, card

    yield make
    for host in made:
        host.close()
        host.deleteLater()
    qapp.processEvents()


def x_in(host: QWidget, x: int) -> int:
    """A place on the screen above x in the window."""
    return host.mapToGlobal(QPoint(x, 0)).x()


def test_perched_bit_stands_on_the_lane_tops_and_its_line_takes_its_whole_floor(qapp, perched):
    _, pet, board, *_ = perched()
    settle(qapp, pet)
    bit = pet.perch.bit
    assert pet.perched() and pet.perch.line() == (40, 100, 560)
    assert bit.isVisible() and bit.geometry().bottom() + 1 == 100 and pet.at.isNull() and pet.pixmap is None
    assert pet.line.x() == 0 and pet.line.width() == pet.width()
    assert pet.span() == pet.floor() == (560 - bitpet.SPRITE_W) / bitpet.OCTANT  # strolls all along
    pet.life.x = 1000.0
    pet.draw()
    assert bit.geometry().right() == 40 + 560 - 1  # no further than the tops go
    board.move(40, 120)
    qapp.processEvents()
    assert bit.geometry().bottom() + 1 == 120  # the board moved: Bit with it
    board.hide()
    qapp.processEvents()
    assert not bit.isVisible()  # no tops in sight: drawn nowhere
    board.show()
    qapp.processEvents()
    assert bit.isVisible()
    pet.hide()  # its panel closed: no Bit anywhere
    assert not bit.isVisible()
    pet.show()
    qapp.processEvents()
    assert bit.isVisible()


def test_perched_bit_takes_a_click_only_on_its_own_pixels_never_on_the_picture_it_carries(qapp, perched):
    host, pet, _, title, _ = perched()
    settle(qapp, pet)
    bit = pet.perch.bit
    mask = bit.mask()
    own = next(QPoint(x, y) for y in range(bit.height()) for x in range(bit.width()) if mask.contains(QPoint(x, y)))
    beside = QPoint(0, bit.height() - 1)
    assert not mask.contains(beside)
    clicks = []
    bit.clicked.connect(lambda: clicks.append(1))
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, beside))
    assert clicks == [] and title.clicks == 1  # through to what lies under it
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, own))
    assert clicks == [1] and title.clicks == 1 and pet.life.action == "jump"
    assert pet.perch.card.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_perched_done_the_picture_comes_up_out_of_its_lane_rides_in_front_of_bit_and_goes_down_into_the_next(
        qapp, perched):
    host, pet, *_ = perched()
    settle(qapp, pet)
    card = QPixmap(200, 80)
    card.fill(QColor("#2e8b57"))
    pet.done(x_in(host, 450), card, lambda: x_in(host, 150))
    aimed(qapp, pet)
    shown, seen, painted = pet.perch.card, [], None
    for _ in range(1000):
        pet.step()
        seen.append((pet.life.action, pet.perch.bit.geometry().center().x(),
                     shown.geometry() if shown.isVisible() else None, shown.clear))
        if pet.life.action == "carry" and painted is None:
            painted = host.grab().toImage().pixelColor(shown.geometry().center()).name()
        if pet.life.action in bitmoves.CHEERS:
            break
    catch = [(place, clear) for action, _, place, clear in seen if action == "catch"]
    assert catch and all(abs(x - 450) <= 2 for action, x, *_ in seen if action == "catch")
    assert catch[0][0].top() > catch[-1][0].top() and catch[0][1] < catch[-1][1] == 1.0  # up into its hands
    carry = [(x, place) for action, x, place, _ in seen if action == "carry"]
    assert carry and all(place is not None and abs(place.center().x() - x) <= 4 for x, place in carry)
    assert painted == "#2e8b57"  # in front of Bit, as on its floor
    drop = [(place, clear) for action, x, place, clear in seen if action == "drop"]
    assert all(abs(x - 150) <= 2 for action, x, *_ in seen if action == "drop")
    assert drop[0][0].top() < drop[-1][0].top() and drop[0][1] > drop[-1][1]  # down into its lane
    assert pet.carried is None and not shown.isVisible()
    assert all(place is None or host.childAt(place.center()) is not shown for _, _, place, _ in seen)


def test_perched_needing_you_bit_hops_down_onto_its_cards_top_edge_for_one_call_and_back_up(qapp, perched):
    """Over the card's lane, down onto its top edge (40 px below the tops), one call, back up: a click beside
    Bit there reaches the card; one on Bit hops it back up at once; motion off holds its call on the tops."""
    host, pet, _, _, card = perched()
    settle(qapp, pet)
    bit = pet.perch.bit
    pet.needs_you(lambda: x_in(host, 400), lambda: host.mapToGlobal(QPoint(0, 140)).y())
    pet.set_mood(0, 1)
    aimed(qapp, pet)
    assert pet.life.then == "call" and pet.life.edge == 40.0
    low, clicked = 0, False
    for _ in range(1000):
        pet.step()
        if bit.geometry().bottom() + 1 > 100:
            low += 1
        if pet.life.action == "call" and not clicked:
            assert bit.geometry().bottom() + 1 == 140 and abs(bit.geometry().center().x() - 400) <= 2
            QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton,
                             pos=bit.mapTo(host, QPoint(0, bit.height() - 1)))
            clicked = card.clicks == 1 and pet.life.action == "call"
            assert clicked
        if low and pet.life.resting():
            break
    assert 0 < low <= bitpet.CALL_FOR + 2 * bitpet.HOP and pet.life.low == 0.0
    assert bit.geometry().bottom() + 1 == 100
    pet.life.x, pet.life.edge = 0.0, None
    pet.needs_you(lambda: x_in(host, 400), lambda: host.mapToGlobal(QPoint(0, 140)).y())
    aimed(qapp, pet)
    for _ in range(500):
        if pet.life.action == "call":
            break
        pet.step()
    own = bit.mask().boundingRect().center()
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=bit.mapTo(host, own))
    assert pet.life.action == "hop" and pet.life.hop_to == 0.0  # a click on Bit: back up at once
    for _ in range(500):
        if pet.life.action != "hop" and pet.life.low == 0.0:
            break
        pet.step()
    pet.life.x, pet.life.edge = 0.0, None
    pet.needs_you(lambda: x_in(host, 400), lambda: host.mapToGlobal(QPoint(0, 140)).y())
    aimed(qapp, pet)
    for _ in range(500):
        if pet.life.action == "call":
            break
        pet.step()
    assert bit.geometry().bottom() + 1 == 140
    pet.set_motion("off")  # calling down on the card's edge: its call held, up on the tops
    assert pet.life.action == "call" and pet.life.low == 0.0 and bit.geometry().bottom() + 1 == 100


def test_a_panel_raised_brings_its_tab_to_the_front_and_only_then_is_bit_raised_over_it(qapp):
    """Perch says moved after Qt's own handling: a panel raised from behind a tab first finds itself on top (its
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
    perch = bitpet.Perch(host, lambda: QRect(sessions.mapToGlobal(QPoint(0, 30)), QSize(sessions.width(), 1)),
                         sessions)
    picture = QPixmap(bitpet.SPRITE_W, bitpet.SPRITE_H)
    picture.fill(QColor("#2e8b57"))

    def draw() -> None:
        perch.show(QRect(QPoint(10, 40), picture.size()), picture, ("still",), QRegion(picture.rect()), None, None)

    perch.moved.connect(draw)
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
        assert [kid for kid in host.children() if isinstance(kid, QWidget)][-2:] == [perch.bit, perch.card]  # then Bit
    finally:
        host.close()
        host.deleteLater()
        qapp.processEvents()


def test_another_home_lets_go_of_a_run_and_its_picture_and_bit_stays_as_far_along(qapp, perched, floor):
    host, pet, *_ = perched()
    settle(qapp, pet)
    card = QPixmap(200, 80)
    card.fill(QColor("#2e8b57"))
    pet.done(x_in(host, 450), card, lambda: x_in(host, 150))
    aimed(qapp, pet)
    for _ in range(5):
        pet.step()
    assert pet.life.goal is not None and pet.carried is not None
    pet.set_stage("floor")
    assert pet.stage == "floor" and pet.life.goal is None and pet.carried is None and pet.life.resting()
    assert not pet.perch.bit.isVisible() and not pet.perch.card.isVisible() and not pet.at.isNull()
    assert pet.life.x <= pet.floor() and pet.line.x() > 0
    pet.set_stage("perch")
    assert pet.perch.bit.isVisible() and pet.at.isNull()
    _, alone = floor()
    alone.set_stage("perch")  # nowhere to perch: its floor
    assert alone.stage == "floor" and not alone.perched()


def test_view_bit_choice_is_saved_and_perched_by_default(qapp):
    assert bitpet.saved_stage() == "perch"  # none saved
    assert bitpet.save_stage("floor") and read_json("config.json")["pet"] == "floor"
    assert bitpet.saved_stage() == "floor"
    merge_json("config.json", pet="somewhere")
    assert bitpet.saved_stage() == "perch"
    assert list(bitpet.STAGES) == list(bitpet.STAGE_SAID) == ["perch", "floor"]
