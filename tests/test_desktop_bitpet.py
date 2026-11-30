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

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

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
