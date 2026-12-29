"""What Bit says (desktop/bitspeech.py, bitsays.py): its bubble in squares with the faces of the sessions it speaks of, its
words even and as long there as they take to read, a click that goes to the session, the pointer that holds it, and what
Bit speaks of as ticked in its menu. In windows no screen shows. Skipped without the desktop extra."""

import dataclasses
import importlib
import itertools
import math
import os
import random
import time
import types

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QWidget
from test_desktop_bitpet import stage  # noqa: F401 - a fixture

from tabmancer import alerts, bitmoves, demo, shutdowns
from tabmancer.config import merge_json, read_json
from tabmancer.desktop import bitpet, bitsays, bitspeech, frame, look, main, peek, peeknews

look.fonts_for_offscreen()
ADA = peeknews.Who("a", "Ada", "claude", "#4db6ac", "needs", "wants to run npm test", "maps/Ada")
KIT = peeknews.Who("k", "Kit", "agy", "#a08ce0", "asks", "asks: which database?", "maps/Kit")
OF_ADA = bitspeech.Spoken("Ada · maps", "needs your OK", (ADA,), "npm test", True, look.RED)
OF_BOTH = bitspeech.Spoken("2 sessions", "need you", (ADA, KIT), "Ada · maps, Kit · maps", tone=look.RED)
LONG = ("An idle Claude Code member wakes by itself for a team message, at most once in five minutes; a member at work gets "
        "it between two steps. Codex and Antigravity members read theirs when their turn ends.")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def host(qapp):
    made = QWidget()
    made.resize(900, 600)
    made.show()
    yield made
    made.close()
    made.deleteLater()


@pytest.fixture
def speech(host):
    made = bitspeech.Speech(host)
    made.lively = False
    return made


def bit(x: int, y: int) -> QRect:
    return QRect(x, y, bitpet.SPRITE_W, bitpet.SPRITE_H)


# --- its shape and words


def test_its_tail_ends_at_bits_face_whichever_side_it_stands(speech):
    over = bit(400, 300)
    for of in (None, OF_ADA):
        speech.say("Undone: ring.", look.TEXT, over, spoken=of)
        assert not speech.stands.intersects(over)  # but for its tail
        tip = speech.tip() + QPointF(speech.pos())
        assert over.contains(tip.toPoint()) and tip.y() < over.top() + 20 and abs(tip.x() - over.center().x()) == 13
        assert speech.geometry().contains(tip.toPoint())
    speech.say("Undone: ring.", look.TEXT, bit(400, 2), 4)  # no room above: under it
    assert speech.below and speech.stands.top() > 2 + bitpet.SPRITE_H - 2
    speech.say("Undone: ring.", look.TEXT, over, off=QRect(440, 250, 40, 40))  # a head at its right: at its left
    tip = speech.tip() + QPointF(speech.pos())
    assert speech.side == "left" and speech.stands.right() < over.left() and tip.x() > speech.stands.right() - 2


@pytest.mark.parametrize("card", [QRect(440, 200, 300, 80), QRect(160, 200, 240, 80), QRect(250, 180, 320, 110)])
def test_it_keeps_off_the_updates_card_which_is_drawn_over_it(speech, host, card):
    there = QWidget(host, objectName=bitspeech.UPDATE_CARD)
    there.setGeometry(card)
    over = bit(400, 300)
    speech.say("Two of the maps team have finished", look.TEXT, over)
    assert speech.stands.intersects(card)  # a card that is not shown is in nobody's way
    there.show()
    speech.say("Two of the maps team have finished", look.TEXT, over)
    assert not speech.stands.intersects(card) and host.rect().contains(speech.stands)
    assert over.contains((speech.tip() + QPointF(speech.pos())).toPoint())  # and still points at Bit


def test_at_a_seat_with_no_bit_there_its_tail_stops_short(speech):
    over = bit(400, 300)
    speech.say("Undone: ring.", look.TEXT, over, face=False)
    assert speech.geometry().bottom() < over.top() + 4


def test_its_words_are_even_and_none_is_lost(speech):
    room = bitspeech.BUBBLE_MOST - 2 * bitspeech.BUBBLE_PAD[0]
    words, wide, high = bitspeech.even([(LONG, "plain")], room, speech.wide)
    assert " ".join(word.text for word in words) == LONG and wide <= room
    assert high == bitspeech.laid([(LONG, "plain")], room, speech.wide)[2]  # no line more for it
    lines = {}
    for word in words:
        lines[word.y] = word.x + speech.wide["plain"].horizontalAdvance(word.text)
    assert len(lines) > 2 and min(lines.values()) > wide * 0.4  # no word alone on the last one
    pieces, wide, _ = bitspeech.even([("x" * 400, "code")], room, speech.wide)
    assert "".join(word.text for word in pieces) == "x" * 400 and wide <= room + 1  # one with no break in it: cut


def test_what_one_wants_is_cut_where_it_is_long(speech):
    speech.say("", look.TEXT, bit(400, 400), spoken=dataclasses.replace(OF_ADA, what="python " + "-m x " * 200))
    assert speech.laid[-1].text.endswith("…") and speech.stands.height() < 130


def test_it_is_in_squares_of_cream_and_its_coloured_words_can_be_read(speech):
    speech.say("Undone: ring.", look.TEXT, bit(400, 300))
    shot, ratio = speech.grab().toImage(), speech.devicePixelRatioF()
    seen = {shot.pixelColor(x, y).name() for x in range(shot.width()) for y in range(int(30 * ratio))}
    assert bitspeech.CREAM in seen
    for colour in ("#8bbf4a", "#4bb3a0", "#ffffff", "#e0c080", look.RED, look.GREEN, look.AMBER, look.BLUE):
        deep = QColor(bitspeech.on_cream(colour))
        ground = bitspeech._light(QColor(bitspeech.CREAM)) + 0.05
        assert ground / (bitspeech._light(deep) + 0.05) >= bitspeech.CLEAR


# --- how it comes and goes


def test_it_moves_only_where_bit_may(speech, qapp):
    speech.say("Undone: ring.", look.TEXT, bit(400, 300))
    assert not speech.timer.isActive()  # all of it at once
    speech.hush()
    assert not speech.isVisible() and not speech.folding.isVisible()
    speech.lively = True
    speech.say("Undone: ring.", look.TEXT, bit(400, 300))
    assert speech.timer.isActive()
    speech.hush()
    assert not speech.isVisible() and not speech.timer.isActive() and speech.folding.isVisible()  # back into Bit
    picture = speech.folding.picture.toImage()
    assert picture.pixelColor(0, picture.height() - 1).alpha() == 0  # with nothing round it
    assert picture.pixelColor(picture.width() // 2, 12).name() == bitspeech.CREAM
    end = time.monotonic() + 3
    while speech.folding.isVisible() and time.monotonic() < end:
        QTest.qWait(20)
    assert not speech.folding.isVisible() and not speech.folding.timer.isActive()


def test_its_timer_ends_with_the_last_word(speech):
    speech.lively = True
    speech.say(LONG, look.TEXT, bit(400, 400))
    end = time.monotonic() + 5
    while speech.timer.isActive() and time.monotonic() < end:
        QTest.qWait(20)
    assert not speech.timer.isActive() and speech.isVisible()


def test_words_stand_as_long_as_they_take_to_read():
    assert bitsays.lasts("Undone: ring.") == pytest.approx(3.0, abs=0.2)
    assert 10 < bitsays.lasts(LONG) <= bitsays.LONG
    assert bitsays.lasts("api: done", news=True) == bitsays.NEWS
    assert bitsays.lasts("short", least=15) == 15


# --- the pointer on it


def test_a_click_goes_to_the_one_under_it_and_words_of_nobody_take_none(speech):
    picked, over = [], bit(400, 300)
    speech.touch.picked.connect(picked.append)
    speech.say("Undone: ring.", look.TEXT, over)
    assert not speech.touch.isVisible()  # what is under it is clicked
    speech.say("2 need you", look.RED, over, spoken=OF_BOTH)
    assert speech.touch.isVisible() and speech.stands.contains(speech.touch.geometry().center())
    second = (speech.faces_at()[1][0] + QPointF(speech.pos()) - QPointF(speech.touch.pos())).toPoint()
    QTest.mouseClick(speech.touch, Qt.MouseButton.LeftButton, pos=second)
    QTest.mouseClick(speech.touch, Qt.MouseButton.LeftButton, pos=QPoint(speech.touch.width() - 5, 5))
    assert picked == ["k", "a"]
    speech.hush()
    assert not speech.touch.isVisible()


def test_the_pointer_holds_what_is_said_and_lets_it_go_a_moment_later(qapp):
    timer = QTimer()
    timer.setSingleShot(True)
    timer.start(7000)
    bitpet.hold(timer, True)
    assert timer.interval() == bitpet.HOLD_MS
    bitpet.hold(timer, True)
    bitpet.hold(timer, False)
    assert 6000 < timer.interval() <= 7000  # what it had left
    timer.start(200)
    bitpet.hold(timer, True)
    bitpet.hold(timer, False)
    assert timer.interval() == bitpet.HELD_MS
    bitpet.hold(timer, True)
    timer.start(5000)  # other words meanwhile
    bitpet.hold(timer, False)
    assert timer.interval() == 5000
    timer.stop()
    bitpet.hold(timer, True)
    assert not timer.isActive()


def test_holding_never_gives_back_more_than_was_left(qapp):
    class Late(QTimer):  # as Linux tells a coarse timer's time: 5 % more than it was given
        def remainingTime(self):
            return self.interval() * 105 // 100

    timer = Late()
    timer.start(7000)
    for _ in range(3):
        bitpet.hold(timer, True)
        bitpet.hold(timer, False)
        assert timer.interval() == 7000


# --- what it speaks of


def test_all_is_on_till_ticked_off_and_the_rest_of_the_settings_stays():
    merge_json("config.json", theme="x", bit_speech=None)
    assert bitsays.offs() == frozenset() and all(bitsays.says(kind) for kind in ("", *bitsays.WORDS))
    assert bitsays.set_says(bitsays.TIPS, False) and bitsays.set_says(bitsays.CLOCK, False)
    assert bitsays.offs() == {bitsays.TIPS, bitsays.CLOCK} and bitsays.says(bitsays.NEEDS) and bitsays.says("")
    assert bitsays.set_says(bitsays.TIPS, True) and bitsays.set_says(bitsays.CLOCK, True)
    assert bitsays.SETTING not in read_json("config.json") and read_json("config.json")["theme"] == "x"
    merge_json("config.json", bit_speech="nonsense")
    assert bitsays.offs() == frozenset()


def test_its_menu_ticks_them(qapp):
    told: list[bool] = []
    held = QMenu()
    menu = bitpet.speech_menu(held, told.append)
    rows = {row.text(): row for row in menu.actions() if not row.isSeparator()}
    assert list(rows) == list(bitsays.WORDS.values()) and all(row.isChecked() for row in rows.values())
    rows["Small talk"].trigger()
    assert told == [True] and bitsays.offs() == {bitsays.TALK}
    other = QMenu()
    again = {row.text(): row.isChecked() for row in bitpet.speech_menu(other, told.append).actions() if not row.isSeparator()}
    assert again["Small talk"] is False and again["Tips"] is True


def test_what_is_wanted_comes_in_two_parts():
    assert peeknews.wanted("asks: Auth method") == ("asks", "Auth method", False)
    assert peeknews.wanted("wants to run npm test") == ("needs your OK", "npm test", True)
    assert peeknews.wanted("wants to edit 3 files") == ("needs your OK", "wants to edit 3 files", False)
    assert peeknews.wanted("needs your OK") == ("needs your OK", "", False)
    assert peeknews.wanted("asks you something") == ("asks you something", "", False)


# --- in the window


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    shown = main.MainWindow(start=False, view="board", workspace="classic")
    shown.resize(1500, 950)
    shown.show()
    shown.poll()
    end = time.monotonic() + 30
    while shown.waiting:
        assert time.monotonic() < end, "waited too long"
        qapp.processEvents()
        time.sleep(0.02)
    if shown.loading is not None:
        shown.loading.skip()
    qapp.processEvents()
    shown.said_timer.stop()
    shown.front.waiting.clear()
    shown.pet.hush()
    yield shown
    shown.settle()
    shown.close()
    shown.deleteLater()
    qapp.processEvents()


def tell(shown, kind: str, session: str, words: str) -> None:
    shown.front.tell(alerts.Event(kind, session, alerts.Told(words, seconds=10)))


def test_news_of_a_session_has_its_face_and_a_click_picks_it(window):
    session = next(s for s in window.snap.sessions.values() if s.session_id in window.front.members and not s.asks)
    team, name = window.front.members[session.session_id]
    tell(window, alerts.DONE, session.session_id, f"{session.project}: waiting for you")
    spoken = window.pet.spoken
    assert window.pet.speech[0] == f"{session.project}: waiting for you"
    assert spoken.how == "is done" and team in spoken.title and name in spoken.title and spoken.what == session.title
    assert [who.session for who in spoken.whos] == [session.session_id]
    assert window.said_timer.interval() == int(bitsays.lasts(spoken.words, news=True) * 1000)
    window.pet.stage.speech.touch.picked.emit(session.session_id)
    assert window.pet.speech is None and window.pet.spoken is None and window.said_timer.interval() == bitpet.HELD_MS


def test_a_click_goes_to_one_the_search_keeps_out_too(window):
    window.set_view("table")
    session = next(iter(window.front.members))
    window.filter_box.setText("nothing is called so")
    assert window.narrowed() and not window.reveal(session)
    window.bubble_picked(session)
    assert not window.narrowed() and window.picked_now() == session


def test_in_space_a_click_picks_the_head_and_the_bubble_knows_where_the_heads_are(window):
    window.apply_workspace("canvas", save=False)
    window.canvas.set_mode("space")
    end = time.monotonic() + 5
    while not window.teams.space.isVisible() and time.monotonic() < end:  # its cards till it has its width
        QTest.qWait(20)
    heads = window.pet.stage.speech.heads()()
    assert len(heads) == len(list(window.teams.space.space.alive())) > 3
    session = next(iter(window.front.members))
    window.bubble_picked(session)
    assert window.picked_now() == session
    window.bubble_picked("gone meanwhile")  # nothing to go to
    assert window.picked_now() == session


def test_the_pointer_on_it_holds_the_queue_too(window):
    session = next(iter(window.snap.sessions.values()))
    tell(window, alerts.DONE, session.session_id, "x: waiting for you")
    touch = window.pet.stage.speech.touch
    touch.hold(True)
    assert window.said_timer.interval() == window.pet.hush_timer.interval() == bitpet.HOLD_MS
    touch.hold(False)
    assert window.said_timer.interval() <= bitsays.LONG * 1000 and window.pet.hush_timer.interval() <= bitsays.LONG * 1000


def test_what_is_off_is_not_said_and_its_place_in_the_queue_goes_too(window):
    session = next(iter(window.snap.sessions.values()))
    bitsays.set_says(bitsays.DONE, False)
    tell(window, alerts.DONE, session.session_id, "x: waiting for you")
    assert window.pet.speech is None
    window.say("Undone: ring.")  # what answers you is always said
    assert window.pet.speech[0] == "Undone: ring."
    window.front.tell(alerts.Event(alerts.IDLE, bit=alerts.Bit("react", "3 sit idle")))
    window.front.tell(alerts.Event(alerts.LIMIT_NEAR, bit=alerts.Bit("worry", "Careful")))
    assert [waits.words for waits in window.front.waiting] == ["3 sit idle", "Careful"]
    bitsays.set_says(bitsays.TIPS, False)
    window.pet.says_changed.emit(True)
    assert [waits.words for waits in window.front.waiting] == ["Careful"] and window.pet.speech[0] == "Undone: ring."


def test_ticked_off_while_it_is_said_it_stops(window):
    window.front.tell(alerts.Event(alerts.IDLE, bit=alerts.Bit("react", "3 sit idle")))
    assert window.pet.speech[0] == "3 sit idle"
    bitsays.set_says(bitsays.TIPS, False)
    window.pet.says_changed.emit(True)
    assert window.pet.speech is None


def test_no_small_talk_with_it_off(window, monkeypatch):
    monkeypatch.setattr(window.pet, "lively", lambda: True)
    window.pet.life.waiting = 0
    bitsays.set_says(bitsays.TALK, False)
    window.pet._say_quip("pet")
    assert window.pet.speech is None
    bitsays.set_says(bitsays.TALK, True)
    window.pet._say_quip("pet")
    assert window.pet.speech[0] in bitpet.QUIPS["pet"]


# --- by the clock


@pytest.fixture
def by_clock(qapp, monkeypatch):
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown = peek.Peek(look.ACCENT, seed=3)
    shown.motion = "off"
    yield shown
    shown.close_all()


def test_by_the_clock_the_card_has_the_same_form_and_its_tail_is_over_bit(by_clock):
    by_clock.know((ADA, KIT), (), True)
    by_clock.set_mood(0, 2)
    by_clock.set_away(True)
    by_clock.step()
    card = by_clock.bubble
    assert card.isVisible() and card.what.rows == (ADA,) and card.x() + card.point == by_clock.spot().x()
    assert bitspeech.CREAM in {card.grab().toImage().pixelColor(card.width() - 20, y).name() for y in range(card.height())}


def test_ticked_off_nothing_is_said_there_but_the_pointer_still_lists_them(by_clock):
    for kind in (bitsays.CLOCK, bitsays.NEEDS):
        bitsays.set_says(kind, False)
        by_clock.know((ADA, KIT), (), True)
        by_clock.set_mood(0, 2)
        by_clock.set_away(True)
        by_clock.step()
        assert by_clock.part == "needs" and not by_clock.bubble.isVisible()  # it calls, and says nothing
        by_clock.point(True)
        assert by_clock.list.isVisible() and by_clock.list.what.rows == (ADA, KIT)
        by_clock.unpoint()
        by_clock.set_away(False)
        bitsays.set_says(kind, True)


def test_its_menu_there_has_the_same_ticks(by_clock):
    told, asked = [], []
    by_clock.says_changed.connect(told.append)
    by_clock.names_asked.connect(lambda: asked.append(True))
    menu = by_clock.build_menu()
    rows = {row.text(): row for row in menu.actions() if not row.isSeparator()}
    assert list(rows) == ["Open tabmancer", "Speech", "Names at the taskbar"]
    ticks = {row.text(): row for row in rows["Speech"].menu().actions() if not row.isSeparator()}
    ticks["Speaks at the taskbar too"].trigger()
    rows["Names at the taskbar"].trigger()
    assert told == [True] and asked == [True] and by_clock.offs == {bitsays.CLOCK}


def test_its_menu_opens_at_bit_there_and_goes_with_a_click_elsewhere(by_clock, monkeypatch):
    by_clock.know((ADA, KIT), (), True)
    by_clock.set_mood(0, 2)
    by_clock.set_away(True)
    by_clock.step()
    by_clock.point(True)
    assert by_clock.list.isVisible()
    for on_bit in (False, True):
        monkeypatch.setattr(by_clock, "on_bit", lambda _at, on_bit=on_bit: on_bit)
        asks = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), by_clock.mapToGlobal(QPoint(5, 5)))
        QApplication.sendEvent(by_clock, asks)
        assert (by_clock.menu is not None) == on_bit == asks.isAccepted()
    menu = by_clock.menu
    assert menu.isVisible() and not by_clock.list.isVisible()  # not both
    by_clock.program_left(Qt.ApplicationState.ApplicationActive)
    assert menu.isVisible()
    by_clock.program_left(Qt.ApplicationState.ApplicationInactive)
    assert not menu.isVisible() and by_clock.menu is None


def test_it_goes_with_its_menu_open(by_clock):
    by_clock.know((ADA,), (), True)
    by_clock.set_mood(0, 1)
    by_clock.set_away(True)
    by_clock.menu = menu = by_clock.build_menu()
    menu.aboutToHide.connect(by_clock.menu_gone)
    menu.popup(QPoint(5, 5))
    by_clock.out_of_sight()
    assert not menu.isVisible() and by_clock.menu is None


# --- it stands still


@pytest.fixture
def moving(speech, monkeypatch):
    """The bubble with a clock of its own: moving(over, seconds, ...) says the same words on and on; where its body was."""
    clock = [1000.0]
    monkeypatch.setattr(bitspeech, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    speech.lively = True

    def go(over, seconds=1.0, words="Two of the maps team have finished", **more):
        seen = []
        for k in range(max(1, round(seconds * 60))):
            clock[0] += 1 / 60
            speech.say(words, look.TEXT, over(k / 60) if callable(over) else over, 41, **more)
            seen.append(QRectF(speech.stood))
        return seen

    go.clock = clock
    return go


def test_it_stands_while_bit_only_stirs_and_its_tail_goes_on_to_bit(speech, moving):
    moving(bit(400, 300), 1.0)
    tips = []

    def stirs(t):
        tips.append((speech.tip() + QPointF(speech.pos())).x())
        return bit(400 + round(18 * math.sin(3 * t)), 300 + round(4 * math.sin(5 * t)))

    first = moving(stirs, 3.0)
    assert max(math.dist(first[0].topLeft().toTuple(), body.topLeft().toTuple()) for body in first) <= 3  # made room for it once
    seen = moving(stirs, 5.0)
    assert len({body.topLeft().toTuple() for body in seen}) == 1 and max(tips) - min(tips) > 30


def test_it_goes_softly_after_bit_and_never_over_its_face(speech, moving):
    way = lambda t: bit(200 + round(150 * t), 400 - round(110 * t))
    moving(way(0), 0.5)
    for back in (False, True):
        seen = []
        for k in range(120):
            over = way(2 - k / 60 if back else k / 60)
            seen += moving(over, 1 / 60)
            assert not speech.stood.toRect().intersects(over.adjusted(12, 17, -12, -14)) and speech.way == "over"
        assert max(math.dist(a.topLeft().toTuple(), b.topLeft().toTuple()) for a, b in itertools.pairwise(seen)) < 8
    moving(way(0), 1.0)
    assert abs(speech.stood.center().x() - way(0).center().x()) <= bitspeech.ALONG + 1  # it came after it
    assert not speech.timer.isActive() or speech.coming()


def test_heads_that_move_leave_an_open_bubble_where_it_is(speech, moving):
    heads: list[QRect] = []
    keep = lambda: heads
    speech.heads = lambda: keep
    off = QRect(455, 300, 40, 10)
    [*_, last] = moving(bit(380, 300), 1.0, off=off)
    side = speech.way
    heads.append(last.toRect())  # one comes under it
    assert moving(bit(380, 300), 1.0, off=off)[-1] == last and speech.way == side
    speech.hush()
    moving.clock[0] += 1
    heads[:] = [last.toRect()]
    moving(bit(380, 300), 0.5, off=off)
    assert not speech.stood.toRect().intersects(heads[0])  # as it opens it keeps off them


def test_where_the_top_begins_it_does_not_go_back_and_forth(speech, moving):
    moving(bit(430, 95), 0.5)
    ways = set()
    for k in range(300):
        moving(bit(417 + round(30 * math.sin(k / 9)), 88 + round(6 * math.sin(k / 5))), 1 / 60)
        ways.add(speech.way)
    assert len(ways) == 1


def test_with_no_room_left_it_slides_to_another_side_once(speech, moving, host):
    moving(bit(200, 45), 0.5)
    assert speech.way == "right"
    seen, ways = [], []
    for k in range(400):
        seen += moving(bit(min(820, 200 + 2 * k), 45), 1 / 60)
        ways.append(speech.way)
    assert ways[-1] == "left" and len([1 for a, b in itertools.pairwise(ways) if a != b]) == 1
    assert max(math.dist(a.topLeft().toTuple(), b.topLeft().toTuple()) for a, b in itertools.pairwise(seen)) < 30  # it slides
    assert host.rect().contains(speech.stands)
    speech.lively = False
    moving(bit(200, 45), 1 / 60)
    assert host.rect().contains(speech.stands) and speech.speed == (0.0, 0.0)  # at once where nothing may move


def test_the_side_is_the_one_for_where_bit_is_going(speech, moving):
    to = bit(300, 45)  # no room over it there
    moving(bit(300, 400), 0.2, to=to)
    way = speech.way
    assert way == "right"
    for k in range(60):
        moving(bit(300, 400 - round(355 * k / 59)), 1 / 60, to=to)
        assert speech.way == way


def test_the_next_words_take_the_same_side_and_their_edge_stays(speech, moving):
    moving(bit(400, 300), 1.0)
    low = speech.stood.bottom()
    moving(bit(400, 300), 1.0, words=LONG)
    assert speech.way == "over" and speech.stood.bottom() == low and speech.stood.height() > 60
    speech.hush()
    moving.clock[0] += 3
    head = QRect(470, 300, 40, 40)
    speech.way = "left"  # the last ones were there
    moving(bit(400, 300), 0.5, off=head)
    assert speech.way == "left"
    speech.hush()
    moving.clock[0] += bitspeech.AGAIN + 1
    moving(bit(400, 300), 0.5)
    assert speech.way == "over"  # long ago: as if there had been none


def test_bit_says_where_it_is_going():
    life = bitpet.Life(random.Random(3))
    life.set_ledges([bitpet.Ledge("floor", 0.0, 200.0, 100.0)])
    life.put_on("floor", 0.2)
    assert life.bound_for() is None
    life.start_hover(200.0, 100.0, air_spot=(120.0, 40.0), hold_frames=60)
    assert life.bound_for() == (120.0, 40.0)
    life._begin_hover_descent()
    life.beat += 1
    assert life.bound_for() == life.hover_end[0]
    life.rest()
    life.put_on("floor", 0.1)
    life.run_to((150.0, 100.0), "call")
    assert life.bound_for() == (150.0, 100.0)


def test_its_tail_is_clear_of_the_antenna_wherever_the_words_stand(speech, host):
    for x in (bitpet.EDGE, 400, host.width() - bitpet.SPRITE_W - bitpet.EDGE):
        over = bit(x, 300)
        speech.say("Two sessions need you, and the longest has waited fifteen minutes.", look.TEXT, over)
        assert speech.tip().x() + speech.x() - over.center().x() == bitspeech.LEAN


@pytest.mark.parametrize(("act", "mark"), (("call", "bang"), ("ask", "ask")))
def test_its_mark_is_not_drawn_under_the_tail_of_its_words(qapp, stage, act, mark):  # noqa: F811
    _host, pet, _ = stage()
    pet.life.waiting = 1

    def marks() -> set[str]:
        pet.life.rest()
        pet.life.calls = bitmoves.CALLS.index("point")  # the call that has the mark
        pet.life.start(act, 120)
        seen = set()
        for _ in range(100):
            pet.step()
            seen |= {one.kind for one in pet.drawn().effects}
        return seen

    assert mark in marks()
    pet.say("Two sessions need you.")
    assert mark not in marks()
    pet.hush()
    assert mark in marks()
