"""Bit by the clock (desktop/peek.py): while the window is away, Bit peeks over the taskbar's edge by the clock, its
head alone in sight; for a session needing you it climbs up onto the edge and calls under a bubble, and goes back
down once nobody does; a click on it brings the window forward, one beside it goes through. Skipped without the
desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import types

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QGuiApplication, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import bitpet, look, peek

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def peeked(qapp, monkeypatch):
    """A Bit by the clock (no full-screen app on this machine's say), gone after the test."""
    monkeypatch.setattr(peek, "busy", lambda: False)
    made = []

    def make() -> peek.Peek:
        shown = peek.Peek(look.ACCENT, seed=3)
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.close_all()
    qapp.processEvents()


def played(shown: peek.Peek, most: int = 400) -> list[float]:
    """The frames under way played out, by hand: how far up Bit was at each."""
    lifts = []
    for _ in range(most):
        if not shown.ticker.isActive():
            return lifts
        shown.step()
        lifts.append(shown.lift)
    raise AssertionError("still moving")


def shape(shown: peek.Peek) -> QRect:
    return shown.mask().boundingRect()


def test_bit_peeks_up_from_the_free_areas_bottom_by_the_clock_wherever_the_taskbar_is():
    screen = QRect(0, 0, 1920, 1080)
    assert peek.edge(screen, QRect(0, 0, 1920, 1032)) == (1920, 1032, False)  # at the bottom: its clock right
    assert peek.edge(screen, QRect(48, 0, 1872, 1080)) == (48, 1080, True)  # on the left: its clock at its foot
    assert peek.edge(screen, QRect(0, 0, 1872, 1080)) == (1872, 1080, False)
    assert peek.edge(screen, screen) == (1920, 1080, False)  # none (hidden): the screen's own bottom
    assert peek.edge(QRect(1920, 0, 2560, 1440), QRect(1920, 0, 2560, 1392)) == (4480, 1392, False)  # a second


def test_away_bit_peeks_its_head_alone_over_the_edge_by_the_clock_and_is_gone_once_the_window_is_back(
        qapp, peeked):
    shown = peeked()
    assert not shown.isVisible()
    shown.set_away(True)
    assert shown.isVisible() and shown.watch.isActive()
    screen = QGuiApplication.primaryScreen()
    across, bottom, _ = peek.edge(screen.geometry(), screen.availableGeometry())
    spot = shown.geometry()
    assert spot.bottom() + 1 == bottom and spot.right() + 1 == across - peek.BY_CLOCK
    seen = shape(shown)
    assert seen.bottom() == shown.height() - 1 and shown.height() - seen.top() <= peek.PEEK_SHOW  # its head
    assert shown.mask() == shown.sprites.mask(shown.key).translated(0, shown.top).intersected(
        QRegion(shown.rect()))  # its own pixels in sight, nothing else
    flags = shown.windowFlags()
    for flag in (Qt.WindowType.WindowStaysOnTopHint, Qt.WindowType.Tool, Qt.WindowType.WindowDoesNotAcceptFocus):
        assert flags & flag
    assert shown.bubble.windowFlags() & Qt.WindowType.WindowTransparentForInput  # never takes a click
    assert not shown.ticker.isActive() and shown.blinker.isActive()  # still: a blink to come, no frames
    shown.set_away(False)
    assert not shown.isVisible() and not shown.watch.isActive() and not shown.blinker.isActive()


def test_needing_you_bit_climbs_onto_the_edge_past_it_and_back_calls_under_its_bubble_and_goes_down_after(
        qapp, peeked):
    shown = peeked()
    shown.set_away(True)
    peeking = shape(shown)
    shown.set_mood(0, 1)
    lifts, spots = [], set()
    for _ in range(200):  # the climb, then its call
        if not shown.ticker.isActive():
            break
        shown.step()
        lifts.append(shown.lift)
        if shown.bubble.isVisible():
            spots.add(shown.bubble.geometry().getRect())
    assert len(spots) == 1  # over Bit, still while its arms move
    assert max(lifts) == peek.CLIMB_UP + peek.BOUNCE and len(lifts) > peek.CLIMB  # past the edge on a bounce...
    assert shown.lift == peek.CLIMB_UP and not shown.climb  # ...and back onto it
    seen = shape(shown)
    assert seen.bottom() == shown.height() - 1 and seen.height() > peeking.height() + peek.CLIMB_UP // 2
    assert shown.life.calls == 1 and shown.caller.isActive()  # one call, the next to come
    bubble = shown.bubble
    assert bubble.isVisible() and bubble.words == "1 session needs you"
    over = shown.on_screen()
    assert bubble.geometry().bottom() + 1 + peek.BUBBLE_GAP == over.top() and bubble.geometry().right() == over.right()
    shown.set_mood(0, 2)
    assert bubble.words == "2 sessions need you"
    shown.set_mood(0, 0)  # answered: back down
    assert not bubble.isVisible()
    lifts = played(shown)
    assert lifts[-1] == 0.0 and max(lifts) <= peek.CLIMB_UP and shape(shown) == peeking
    assert shown.life.resting() and not shown.caller.isActive() and not bubble.isVisible()


def test_calm_bit_climbs_up_without_a_bounce(qapp, peeked):
    shown = peeked()
    shown.tell("calm", "full")
    shown.set_away(True)
    shown.set_mood(0, 1)
    lifts = played(shown)
    assert max(lifts) == peek.CLIMB_UP and shown.lift == peek.CLIMB_UP and shown.bubble.isVisible()


def test_motion_off_bit_is_up_calling_or_down_peeking_at_once_and_never_moves(qapp, peeked):
    shown = peeked()
    shown.tell("pixels", "off")
    shown.set_away(True)
    shown.set_mood(0, 1)
    assert shown.lift == peek.CLIMB_UP and not shown.climb and not shown.ticker.isActive()
    assert shown.life.action == "call" and shown.life.beat == bitpet.CALL_HELD and shown.bubble.isVisible()
    assert not shown.blinker.isActive() and not shown.caller.isActive()
    shown.set_mood(0, 0)
    assert shown.lift == 0.0 and shown.life.resting() and not shown.bubble.isVisible()
    assert not shown.ticker.isActive()


def test_up_while_out_of_sight_bit_is_there_at_once_when_it_comes_back_into_sight(qapp, peeked):
    shown = peeked()
    shown.set_mood(0, 1)  # the window in sight: no Bit by the clock, nothing plays
    assert not shown.isVisible() and shown.lift == peek.CLIMB_UP and not shown.ticker.isActive()
    shown.set_away(True)
    assert shown.lift == peek.CLIMB_UP and shown.life.action == "call"  # calling as it comes into sight


def test_a_click_on_bit_brings_the_window_forward_and_one_beside_it_goes_through(qapp, peeked):
    shown = peeked()
    shown.set_away(True)
    told = []
    shown.forward.connect(lambda: told.append(True))
    QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=QPoint(0, 0))  # clear: what is under it takes it
    assert told == []
    QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=shape(shown).center())
    assert told == [True]


def test_with_b_away_or_a_full_screen_app_there_is_no_bit_by_the_clock(qapp, peeked, monkeypatch):
    shown = peeked()
    shown.set_away(True)
    shown.tell("away", "full")
    assert not shown.isVisible() and not shown.watch.isActive()
    shown.tell("pixels", "full")
    assert shown.isVisible()
    monkeypatch.setattr(peek, "busy", lambda: True)
    shown.watch.timeout.emit()  # looked for again
    assert not shown.isVisible() and shown.watch.isActive()  # looked for till it is gone
    monkeypatch.setattr(peek, "busy", lambda: False)
    shown.watch.timeout.emit()
    assert shown.isVisible()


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
