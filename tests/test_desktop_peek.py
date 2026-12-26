"""Bit by the clock (desktop/peek.py): while the window is away it comes by jetpack, holds on to the taskbar's edge by the
clock, climbs up for one that needs you and calls, with a card over it that says how many, or who and what for where names
are on; the pointer on it lists them; the short notes come once each; the window back, it goes down behind the edge.
Drawn in windows no screen shows. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import types
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look, peek, peeknews
from tabmancer.desktop.panelparts import Face
from tabmancer.sessions import NO_WORDS, Status

look.fonts_for_offscreen()
START = QPoint(60, 200)
ADA = peeknews.Who("a", "Ada", "claude", "#4db6ac", "needs", "wants to run npm test", "maps/Ada")
KIT = peeknews.Who("k", "Kit", "agy", "#a08ce0", "asks", "asks: which database?", "maps/Kit")
MOSS = peeknews.Who("m", "Moss", "codex", "#9bc053", "needs", "wants to edit 3 files", "maps/Moss")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clocked:
    """A Bit by the clock whose time goes only as the test lets it: its own timers never fire."""

    def __init__(self, hour: int = 14) -> None:
        self.now = 100.0
        self.due: float | None = None  # still: when it is next to do something
        self.peek = peek.Peek(look.ACCENT, seed=3)
        self.peek.time = lambda: self.now
        self.peek.clock = lambda: datetime(2026, 12, 25, hour)
        self.halt()

    def halt(self) -> None:
        for timer in (self.peek.ticker, self.peek.nudger, self.peek.settling, self.peek.linger, self.peek.watch):
            timer.blockSignals(True)

    def go(self, seconds: float) -> list[float]:
        """So long, frame after frame where it moves, and straight on to what is next where it is still: its heights."""
        shown, end, highs = self.peek, self.now + seconds, []
        while self.now < end - 1e-9 and shown.isVisible():
            if shown.ticker.isActive():
                self.now, self.due = self.now + shown.ticker.interval() / 1000, None
                shown.step()
            else:
                self.due = self.due or self.now + shown.nudger.interval() / 1000
                if self.due > end:
                    break
                self.now, self.due = self.due, None
                shown.nudge()
            highs.append(shown.high)
        self.now = max(self.now, end)
        return highs

    def still(self, most: float = 30.0) -> None:
        begun = self.now
        while self.peek.ticker.isActive():
            self.go(0.03)
            assert self.now - begun < most, "still moving"


@pytest.fixture
def by_clock(qapp, monkeypatch):
    """No full-screen app on this machine's say; gone after the test."""
    monkeypatch.setattr(peek, "busy", lambda: False)
    made = []

    def make(**more) -> Clocked:
        made.append(Clocked(**more))
        return made[-1]

    yield make
    for one in made:
        one.peek.close_all()
    qapp.processEvents()


def there(one: Clocked) -> peek.Peek:
    """Away, and holding on to the edge."""
    one.peek.set_away(True)
    one.go(2.0)
    one.still()
    return one.peek


def test_bit_holds_on_to_the_free_areas_bottom_by_the_clock_wherever_the_taskbar_is():
    screen = QRect(0, 0, 1920, 1080)
    assert peek.edge(screen, QRect(0, 0, 1920, 1032)) == (1920, 1032, False)  # at the bottom: its clock right
    assert peek.edge(screen, QRect(48, 0, 1872, 1080)) == (48, 1080, True)  # on the left: its clock at its foot
    assert peek.edge(screen, QRect(0, 0, 1872, 1080)) == (1872, 1080, False)
    assert peek.edge(screen, screen) == (1920, 1080, False)  # none (hidden): the screen's own bottom
    assert peek.edge(QRect(1920, 0, 2560, 1440), QRect(1920, 0, 2560, 1392)) == (4480, 1392, False)  # a second


def test_it_comes_by_jetpack_from_where_the_window_was_and_catches_the_edge(by_clock):
    one = by_clock()
    shown = one.peek
    assert not shown.isVisible()
    shown.set_away(True, None, START)
    assert shown.isVisible() and shown.flight is not None and shown.ticker.interval() == peek.FLIGHT_MS
    first = shown.geometry()
    assert (first.center() - START).manhattanLength() < 80  # from there
    across = []
    while shown.flight is not None:
        one.go(0.016)
        across.append(shown.x())
    assert across == sorted(across) and one.now - 100 <= 2.1  # on its way without turning back, soon there
    one.still()
    assert shown.high == peek.LOW and shown.part == "quiet"
    screen = QGuiApplication.primaryScreen()
    end, bottom, _ = peek.edge(screen.geometry(), screen.availableGeometry())
    assert shown.geometry().bottom() + 1 == bottom  # no taskbar here: on the bottom of the screen
    picture = shown.drawn()
    seen = [(x, y) for x in range(picture.width()) for y in range(picture.height()) if picture.pixelColor(x, y).alpha() > 40]
    assert max(shown.x() + x for x, _y in seen) < end - peek.BY_CLOCK + 6
    assert 25 <= peek.AIR[1] - min(y for _x, y in seen) <= 40  # its head alone over it
    for flag in (Qt.WindowType.WindowStaysOnTopHint, Qt.WindowType.Tool, Qt.WindowType.WindowDoesNotAcceptFocus):
        assert shown.windowFlags() & flag
    assert shown.bubble.windowFlags() & Qt.WindowType.WindowTransparentForInput  # never takes a click
    assert not shown.ticker.isActive() and shown.nudger.isActive()  # still: a blink to come, no frames


class Screen:
    def __init__(self, whole: QRect, free: QRect) -> None:
        self.geometry, self.availableGeometry = (lambda: QRect(whole)), (lambda: QRect(free))


@pytest.mark.parametrize(("whole", "free", "bare"), [
    ((0, 0, 1920, 1080), (0, 0, 1920, 1032), False),
    ((0, 0, 1920, 1080), (0, 0, 1920, 1080), True),  # one that hides itself, or none
    ((0, 0, 1920, 1080), (62, 0, 1858, 1080), True),  # at the left
    ((0, 0, 1920, 1080), (0, 0, 1858, 1080), True),  # at the right
    ((1920, 0, 2560, 1440), (1920, 0, 2560, 1392), False),  # a second screen
    ((0, -1080, 1920, 1080), (0, -1080, 1920, 1080), True),  # one above another
])
def test_on_any_screen_and_wherever_the_taskbar_is_it_stays_on_that_screen_whole(by_clock, whole, free, bare):
    whole, free = QRect(*whole), QRect(*free)
    one = by_clock()
    shown = one.peek
    shown.set_away(True, Screen(whole, free), whole.topLeft() + QPoint(700, 600))
    while shown.flight is not None:
        assert whole.contains(shown.geometry())
        one.go(0.016)
    one.still()
    assert whole.contains(shown.geometry()) and shown.bare is bare
    picture = shown.drawn()
    hand = picture.pixelColor(peek.AIR[0] - 25, peek.AIR[1] - (3 if bare else -2))
    assert hand.alpha() == 255 and hand.lightness() > 200  # its hands in sight
    shown.know((ADA, KIT, MOSS), (), True)
    shown.set_mood(0, 3)
    one.go(0.5)
    assert free.contains(shown.bubble.geometry())


def test_its_screen_unplugged_it_goes_on_by_the_clock_of_the_one_left(by_clock):
    """Qt lets go of a screen that is gone: asked for its size, it raised every second till the window was back."""
    bit = by_clock()
    gone = types.SimpleNamespace(geometry=lambda: QRect(3000, 0, 800, 800), availableGeometry=lambda: QRect(3000, 0, 800, 760))
    bit.peek.set_away(True, gone)
    bit.go(2)
    assert bit.peek.x() > 2900
    bit.peek.screen_gone(QGuiApplication.primaryScreen())  # another one: nothing to it
    assert bit.peek.screen_now is gone
    gone.geometry = gone.availableGeometry = lambda: 1 / 0
    bit.peek.screen_gone(gone)
    bit.go(2)
    assert bit.peek.isVisible() and QGuiApplication.primaryScreen().geometry().contains(bit.peek.geometry().center())


def test_a_program_that_fills_the_screen_meanwhile_is_not_flown_over(by_clock, monkeypatch):
    one = by_clock()
    shown = one.peek
    monkeypatch.setattr(peek, "busy", lambda: True)
    shown.set_away(True, None, START)
    assert not shown.isVisible() and shown.flight is None  # there already: it does not set off
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown.place()
    assert shown.isVisible() and shown.flight is None  # gone: up from behind the edge
    shown.set_away(False)
    one.go(1.0)
    shown.set_away(True, None, START)
    one.go(0.3)
    assert shown.flight is not None
    monkeypatch.setattr(peek, "busy", lambda: True)
    one.go(0.05)
    assert not shown.isVisible() and shown.watch.isActive()


def test_the_window_back_it_goes_down_behind_the_edge(by_clock):
    one = by_clock()
    shown = there(one)
    shown.set_away(False)
    assert shown.isVisible() and not shown.watch.isActive()
    highs = one.go(1.0)
    assert not shown.isVisible() and min(highs) < 0 and len(highs) > 8 and not shown.ticker.isActive()
    shown.set_away(True, None, START)
    one.go(0.3)
    shown.set_away(False)  # in the air still: none
    assert not shown.isVisible()


def test_one_that_needs_you_it_climbs_up_past_the_edge_and_back_calls_and_calls_again(by_clock):
    one = by_clock()
    shown = there(one)
    shown.set_mood(3, 1)
    highs = one.go(3.0)
    assert max(highs) > peek.UP + 1 and shown.high == peek.UP
    called = shown.called
    assert shown.bubble.isVisible() and shown.bubble.what.title == "1 session needs you"
    geometry = shown.bubble.geometry()
    one.go(3.0)
    assert shown.called == called and not shown.ticker.isActive()  # between two calls: still
    one.go(6.0)
    assert shown.called == pytest.approx(called + peek.CALL_S, abs=0.2) and shown.bubble.geometry() == geometry
    shown.set_mood(2, 2)
    assert shown.bubble.what.title == "2 sessions need you"
    one.go(0.2)
    assert shown.called > called + peek.CALL_S  # a new one: a call at once
    shown.set_mood(4, 0)
    assert shown.part == "yes"  # answered: a nod
    one.go(4.0)
    one.still()
    assert shown.high == peek.LOW and shown.part == "quiet" and not shown.bubble.isVisible()


def test_who_needs_you_and_what_for_is_said_only_with_names_on(by_clock):
    one = by_clock()
    shown = there(one)
    shown.know((ADA, KIT, MOSS), (), False)
    shown.set_mood(0, 3)
    one.go(1.0)
    assert not shown.bubble.what.rows and shown.bubble.what.title == "3 sessions need you"
    shown.point(True)
    assert not shown.list.what.rows and shown.list.isVisible() and not shown.bubble.isVisible()
    shown.unpoint()
    shown.know((ADA, KIT, MOSS), (), True)
    shown.set_mood(0, 3)
    one.go(0.5)
    assert shown.bubble.what.rows == (ADA,) and shown.bubble.what.foot == "and 2 more need you"
    one.go(peek.CARD_S)
    assert not shown.bubble.what.rows and shown.bubble.what.title == "3 sessions need you"  # then how many alone
    shown.know((ADA, KIT, MOSS, peeknews.Who("r", "Rue", "claude", "", "needs", "needs your OK")), (), True)
    shown.set_mood(0, 4)
    one.go(0.5)
    assert shown.bubble.what.foot == "and 3 more need you"  # a new one: said again


def test_the_pointer_on_it_lists_them_and_a_click_on_one_opens_its_tab(by_clock):
    one = by_clock()
    shown = there(one)
    opened, forward = [], []
    shown.opened.connect(opened.append)
    shown.forward.connect(lambda: forward.append(True))
    shown.know((ADA, KIT, MOSS), (), True)
    shown.set_mood(0, 3)
    one.go(1.0)
    shown.point(True)
    one.go(0.5)
    listing = shown.list
    assert listing.what.rows == (ADA, KIT, MOSS) and listing.isVisible() and not shown.bubble.isVisible()
    QTest.mouseMove(listing, QPoint(40, 5 + 31 + 12))
    assert listing.lit == 1
    QTest.mouseClick(listing, Qt.MouseButton.LeftButton, pos=QPoint(40, 5 + 31 + 12))
    assert opened == ["k"] and not forward
    shown.point(True)
    QTest.mouseClick(listing, Qt.MouseButton.LeftButton, pos=QPoint(40, listing.height() - 14))
    assert forward == [True]
    shown.point(False)
    assert shown.on_it and shown.linger.isActive()  # a moment, to get from Bit to its list
    shown.unpoint()
    one.go(1.0)
    assert not listing.isVisible() and shown.bubble.isVisible()


def test_with_nobody_needing_you_the_pointer_says_how_many_are_at_work(by_clock):
    one = by_clock()
    shown = there(one)
    shown.set_mood(5, 0)
    shown.point(True)
    assert (shown.list.what.title, shown.list.what.words) == ("5 at work", "nobody needs you")
    assert shown.high == peek.LOW


def test_all_done_is_said_once_after_a_while_and_not_between_two_turns(by_clock):
    one = by_clock()
    shown = there(one)
    shown.know((), {"a", "k"}, False)
    shown.set_mood(2, 0)
    shown.know((), {"m"}, False)
    shown.set_mood(1, 0)
    shown.know((), {"m"}, False)  # its turn over, a command of its own still running
    shown.set_mood(0, 0)
    assert not shown.settling.isActive()
    shown.know((), (), False)
    shown.set_mood(0, 0)
    assert shown.settling.isActive() and shown.part == "quiet"
    shown.know((), {"a"}, False)
    shown.set_mood(1, 0)
    assert not shown.settling.isActive()  # only between two turns
    shown.know((), (), False)
    shown.set_mood(0, 0)
    shown.settling.stop()
    shown.all_done()
    one.go(0.5)
    assert shown.part == "done" and shown.bubble.what.words == "3 sessions have finished"
    one.go(peek.NOTES["done"] + 2)
    assert shown.part == "quiet" and not shown.bubble.isVisible()
    shown.set_mood(0, 0)
    assert not shown.settling.isActive()  # once


def test_a_limit_and_the_week_are_said_one_after_the_other_and_the_present_opens_wrapped(by_clock):
    one = by_clock()
    shown = one.peek
    wrapped, forward = [], []
    shown.wrapped.connect(lambda: wrapped.append(True))
    shown.forward.connect(lambda: forward.append(True))
    shown.week()  # the window in sight: Bit in it brings the present
    assert not shown.notes
    there(one)
    stopped = types.SimpleNamespace(session_id="r", status=Status.LIMIT, exit=None, signed_in_again=False,
                                    resets=datetime.now().replace(hour=21, minute=40) + timedelta(days=1))
    shown.stopped(stopped)
    shown.week()
    one.go(1.0)
    assert shown.part == "stopped" and shown.bubble.what.words.startswith("it lifts at ") and "21:40" in shown.bubble.what.words
    one.go(peek.NOTES["stopped"] + 1)
    assert shown.part == "week" and shown.bubble.what == peeknews.WEEK
    one.go(1.0)
    middle = QPoint(peek.AIR[0], peek.AIR[1] - 20)
    QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=middle)
    assert wrapped == [True] and not forward
    shown.set_mood(0, 1)  # one that needs you comes before it
    assert shown.part == "needs"


def test_at_night_with_nothing_at_work_it_sleeps_and_wakes_for_you(by_clock):
    one = by_clock(hour=2)
    shown = there(one)
    one.go(peek.SLEEPY_S + 10)
    assert shown.part == "night"
    one.still(12)  # two breaths, then still for a while
    shown.set_mood(1, 0)
    assert shown.part == "quiet"
    day = by_clock()
    there(day)
    day.go(peek.SLEEPY_S + 10)
    assert day.peek.part == "quiet"


def test_calm_it_does_not_fly_nor_bounce_nor_wave(by_clock):
    one = by_clock()
    shown = one.peek
    shown.tell("calm", "full")
    shown.set_away(True, None, START)
    assert shown.flight is None
    one.still()
    shown.set_mood(0, 1)
    highs = one.go(3.0)
    assert max(highs) <= peek.UP + 0.2 and shown.high == peek.UP and shown.called < 0 and shown.bubble.isVisible()
    shown.set_away(False)
    assert not shown.isVisible()


def test_motion_off_everything_is_there_at_once_and_nothing_moves(by_clock):
    one = by_clock()
    shown = one.peek
    shown.tell("pixels", "off")
    shown.set_away(True, None, START)
    assert shown.flight is None and shown.high == peek.LOW and not shown.ticker.isActive()
    shown.set_mood(0, 1)
    assert shown.high == peek.UP and shown.bubble.isVisible() and shown.bubble.much == 1.0 and not shown.ticker.isActive()
    shown.set_mood(0, 0)
    one.go(3.0)
    assert shown.high == peek.LOW and not shown.bubble.isVisible() and not shown.ticker.isActive()


def test_a_click_on_bit_brings_the_window_forward_and_one_beside_it_is_not_its(by_clock):
    one = by_clock()
    shown = there(one)
    told = []
    shown.forward.connect(lambda: told.append(True))
    QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))  # clear
    assert told == []
    QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=QPoint(peek.AIR[0], peek.AIR[1] - 12))
    assert told == [True]


def test_where_a_clear_window_takes_clicks_it_has_bits_own_shape_soft_edge_and_all(by_clock, monkeypatch):
    one = by_clock()
    shown = there(one)
    assert os.name != "nt" or shown.mask().isEmpty()  # Windows lets a click through where it is clear
    monkeypatch.setattr(peek.sys, "platform", "linux")
    shown.shape()
    monkeypatch.undo()
    picture = shown.drawn()
    assert shown.mask().contains(QPoint(peek.AIR[0], peek.AIR[1] - 12)) and not shown.mask().contains(QPoint(2, 2))
    assert all(shown.mask().contains(QPoint(x, y)) for x in range(picture.width()) for y in range(picture.height())
               if picture.pixelColor(x, y).alpha() > 130)


def test_with_b_away_or_a_full_screen_app_there_is_no_bit_by_the_clock(by_clock, monkeypatch):
    one = by_clock()
    shown = there(one)
    shown.tell("away", "full")
    assert not shown.isVisible() and not shown.watch.isActive()
    shown.tell("pixels", "full")
    assert shown.isVisible() and shown.flight is None  # it comes up from behind the edge
    monkeypatch.setattr(peek, "busy", lambda: True)
    shown.place()  # looked for again
    assert not shown.isVisible() and shown.watch.isActive()  # looked for till it is gone
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown.place()
    assert shown.isVisible()


def test_a_card_stays_on_the_screen(by_clock):
    card = by_clock().peek.bubble
    free = QRect(0, 0, 300, 400)
    card.say(peeknews.Say(rows=(ADA,)), 310, 200, free=free)
    assert free.contains(card.geometry())
    card.say(peeknews.Say(rows=(ADA,)), -20, 200, True, free)
    assert free.contains(card.geometry())
    assert card.what.rows == (ADA,) and peek.Listing().row(QPointF(4, 4)) == -1


def session(**more):
    return types.SimpleNamespace(**{"session_id": "a", "project": "maps", "cli": "claude", "asks": "", "last_action": "", "last_command": "", **more})


@pytest.mark.parametrize(("more", "words"), [
    ({"asks": "Auth method"}, "asks: Auth method"),
    ({"asks": NO_WORDS}, "asks you something"),
    ({"last_action": "Try the maps offline", "last_command": "npm test"}, "wants to run npm test"),
    ({"last_action": "Edit map.ts"}, "wants to edit map.ts"),
    ({"last_action": "Run pytest"}, "wants to run pytest"),
    ({"last_action": "Try the maps offline"}, "Try the maps offline"),
    ({"last_action": "Msg lead"}, "needs your OK"),
    ({}, "needs your OK"),
])
def test_what_one_that_needs_you_wants(more, words):
    assert peeknews.wants(session(**more)) == words


def test_each_that_needs_you_has_the_face_it_has_in_the_window():
    face = Face("Ada", "claude", "needs", True, False, "#4db6ac", "", "needs your OK", "maps/Ada")
    found = peeknews.needing([session(), session(session_id="x", asks="Which one")], lambda sid: [face] if sid == "a" else [])
    assert found == (peeknews.Who("a", "Ada", "claude", "#4db6ac", "needs", "needs your OK", "maps/Ada"),
                     peeknews.Who("x", "maps", "claude", "", "asks", "asks: Which one", ""))


def test_names_at_the_taskbar_are_off_until_turned_on(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    assert not peeknews.names_on()
    assert peeknews.set_names(True) and peeknews.names_on()
    assert peeknews.set_names(False) and not peeknews.names_on()


@pytest.mark.parametrize(("platform", "state", "result", "is_busy"), [
    ("win32", 3, 0, True),  # a full-screen Direct3D app
    ("win32", 4, 0, True),  # presentation mode
    ("win32", 1, 0, True),  # locked, a screen saver
    ("win32", 5, 0, False),  # takes notifications
    ("win32", 3, -2147467259, False),  # Windows could not say
    ("linux", 3, 0, False),
])
def test_busy_is_what_windows_says_of_full_screen_apps_and_never_elsewhere(monkeypatch, platform, state, result,
                                                                          is_busy):
    def query(held) -> int:
        held._obj.value = state
        return result

    monkeypatch.setattr(peek.sys, "platform", platform)
    monkeypatch.setattr(peek.ctypes, "windll", types.SimpleNamespace(
        shell32=types.SimpleNamespace(SHQueryUserNotificationState=query)), raising=False)
    assert peek.busy() is is_busy
