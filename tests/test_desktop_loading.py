"""The first reading on the window (loading.py): Bit's figure eight, the dots it leaves, the way down."""

from __future__ import annotations

import math
import os
from dataclasses import replace
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import importlib

    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QHideEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import marks
from tabmancer.desktop import bitpet, frame, loading, loadspell, main, teamgraph
from tabmancer.store import SESSIONS_STEP, TEAMS_STEP, Read

STEP = 1 / 30


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    """A window over the demo's world with the loading's clock stopped: step() is its clock."""
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    made = []
    with frame.made_up_world(True):
        def make(width=1500, height=900, workspace="canvas"):
            shown = main.MainWindow(start=False, demo=True, workspace=workspace)
            made.append(shown)
            shown.resize(width, height)
            shown.show()
            qapp.processEvents()
            shown.loading.timer.setInterval(10_000_000)
            shown.loading.timer.timeout.disconnect()
            shown.store.progress = None  # the tests tell it
            return shown

        yield make
        for shown in made:
            shown.settle()
            shown.close()
            shown.deleteLater()
        qapp.processEvents()


def step(shown, seconds: float) -> None:
    for _ in range(round(seconds / STEP)):
        if shown.loading is None:
            return
        shown.loading.advance(STEP)


def snapshot(shown):
    return shown.store.poll()


# --- the way it flies ------------------------------------------------------------------------------------------


def way(home=(60.0, 40.0)) -> loading.Way:
    return loading.Way(home, (750.0, 420.0), 330.0, 150.0, 1.0)


@pytest.mark.parametrize("home", [(60.0, 40.0), (1440.0, 40.0), (400.0, 860.0)])
def test_the_way_is_one_line_without_a_leap_from_its_floor_to_its_floor(home):
    flown = way(home)
    flown.finish(1.4, home)
    assert flown.at(0.0) == home and flown.at(flown.down_at) == home
    ts = [i / 240 for i in range(round((flown.down_at + 0.2) * 240))]
    spots = [flown.at(t) for t in ts]
    assert max(math.dist(a, b) for a, b in pairwise(spots)) < 9  # 240 a second: some 2000 pixels at the most
    xs, ys = [x for x, _ in spots], [y for _, y in spots]
    assert max(xs) >= 1075 and min(ys) >= 0 and min(xs) <= 425  # both loops


def test_the_list_in_it_ends_the_eight_it_is_in_and_begins_no_other():
    for told in (0.0, 1.2, 1.7, 2.9, 3.5, 4.1, 6.6, 9.0):
        flown = way()
        flown.finish(told, (60.0, 40.0))
        assert flown.out_at >= told and flown.out_at - max(told, flown.in_at) <= loading.LAP + 1e-6
        laps = (flown.out_at - flown.in_at) / loading.LAP
        assert abs(laps - math.floor(laps) - 0.75) < 0.1  # out at the far end on its floor's side
        flown.finish(told + 0.1, (0.0, 0.0))  # told once
        assert flown.floor == (60.0, 40.0)


def test_told_to_land_it_comes_down_from_where_it_is():
    flown = way()
    before = flown.at(2.3)
    flown.land(2.3, (60.0, 40.0))
    assert math.dist(flown.at(2.3), before) < 1e-6 and flown.down_at - 2.3 < 1.0
    assert math.dist(flown.at(2.31), before) < 20  # at the speed it had


def test_its_tricks_go_round_and_never_the_same_twice_running():
    flown = way()
    seen = []
    for i in range(round(9 * loading.LAP * 60)):
        what, _ = flown.trick(1.0 + i / 60)
        if what and (not seen or seen[-1] != what):
            seen.append(what)
    assert seen[:6] == ["roll", "flip", "wave"] * 2


# --- on the window ---------------------------------------------------------------------------------------------


def test_it_flies_the_eight_leaves_the_sessions_read_as_dots_and_they_become_its_heads(qapp, window):
    shown = window()
    flown = shown.loading
    snap = snapshot(shown)
    live = [s for s in snap.sessions.values() if s.cli == "claude"][:6]
    top = shown.canvas.top_hud.left
    step(shown, 1.0)
    assert flown.way is not None and shown.pet.isHidden()
    for n, s in enumerate(live, 1):
        shown.reading_told(SESSIONS_STEP, n, 9, Read(s.session_id, s.project, True))
        step(shown, 0.2)
    assert top.isVisible() and top.says("reading") == "Reading 6 of 9" and top.says("open") is None
    wide = top.width_then()
    shown.reading_told(SESSIONS_STEP, 9, 9, Read("old", "blog", False))
    step(shown, 0.2)
    assert top.width_then() == wide and set(flown.spots) == {s.session_id for s in live} | {"old"}
    assert len({hue for *_, hue in flown.dots}) > 1 and flown.trail
    assert not flown.grab().toImage().isNull()
    shown.reading_told(TEAMS_STEP, 0, 0)
    flown.first_read = -1e9  # no quick reading
    space = shown.teams.space
    clock = [space.now()]
    space.now = lambda: clock[0]
    shown.take(shown.store, snap, False, "", more=True)
    assert shown.snap is snap and top.says("open") is not None and top.says("reading") is None  # yours at once
    assert shown.loading is flown and shown.pet.isHidden()
    for n in space.space.alive():
        if n.session in flown.spots and not n.pinned:
            spot = space.to_screen(n.x, n.y)
            at = space.mapTo(shown, QPoint(round(spot.x()), round(spot.y())))
            assert math.dist((at.x(), at.y()), flown.spots[n.session]) < 3
    assert space.gathered(clock[0]) == 0.0
    clock[0] += 5
    assert space.gathered(clock[0]) == 1.0
    step(shown, 0.3)
    assert space.watched is not None  # the heads awake look at it
    step(shown, loading.LAP + 1.5)
    assert shown.loading is None and not shown.pet.isHidden() and space.watched is None
    assert math.dist(flown_floor(shown), feet(shown)) < 3


def flown_floor(shown):
    spot = shown.pet.rest_spot()
    return spot.x(), spot.y()


def feet(shown):
    at = shown.pet.at
    return at.center().x(), at.bottom() + 1


def test_a_reading_over_before_it_is_up_flies_one_eight_at_the_most(qapp, window):
    shown = window()
    step(shown, 0.4)
    shown.take(shown.store, snapshot(shown), False, "", more=True)
    flown = shown.loading
    assert flown.way.out_at < flown.way.in_at + loading.LAP
    step(shown, 4.5)
    assert shown.loading is None and not shown.pet.isHidden()


@pytest.mark.parametrize("how", ["key", "drag", "click"])
def test_a_key_or_a_drag_sends_it_down_at_once_and_a_click_goes_through(qapp, window, how):
    shown = window()
    step(shown, 1.6)
    flown = shown.loading
    assert flown.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert shown.childAt(shown.canvas.bottom_hud.geometry().center()) is not flown
    handle, at = shown.windowHandle(), QPoint(700, 700)
    if how == "key":
        QTest.keyClick(handle, Qt.Key.Key_Shift)
    else:
        QTest.mousePress(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        if how == "drag":
            QTest.mouseMove(handle, at + QPoint(60, 30))
        QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
    assert (flown.way.out_at < math.inf) == (how != "click")
    if how != "click":
        step(shown, 1.4)
        assert not shown.pet.isHidden() and shown.loading is flown  # down on its floor, the reading goes on
        shown.reading_told(SESSIONS_STEP, 4, 9)
        step(shown, 0.1)
        assert shown.canvas.top_hud.left.says("reading") == "Reading 4 of 9"


@pytest.mark.parametrize("still", ["off", "calm", "away", "small"])
def test_no_flight_with_no_motion_no_bit_or_no_room(qapp, window, monkeypatch, still):
    if still in ("off", "calm"):
        monkeypatch.setattr(teamgraph, "motion", lambda: still)
    elif still == "away":
        monkeypatch.setattr(bitpet, "saved_way", lambda: "away")
    shown = window(*((620, 440) if still == "small" else (1500, 900)))
    step(shown, 0.2)
    flown = shown.loading
    assert flown.way is None and flown.down and not shown.pet.isHidden()
    shown.reading_told(SESSIONS_STEP, 2, 9, Read("a", "blog", True))
    step(shown, 0.2)
    assert not flown.dots and shown.canvas.top_hud.left.says("reading") == "Reading 2 of 9"
    assert not flown.grab().toImage().isNull()
    shown.take(shown.store, snapshot(shown), False, "", more=True)
    if still in ("off", "calm"):
        assert shown.loading is None and shown.teams.space.gathered_till == -math.inf  # at once
    step(shown, 1.0)
    assert shown.loading is None and shown.canvas.top_hud.left.says("reading") is None


@pytest.mark.parametrize("where", ["list", "classic"])
def test_over_a_list_it_comes_down_as_soon_as_the_list_is_in(qapp, window, where):
    shown = window(workspace="classic" if where == "classic" else "canvas")
    if where == "list":
        shown.canvas.set_mode("list")
    step(shown, 1.6)
    shown.take(shown.store, snapshot(shown), False, "", more=True)
    flown = shown.loading
    assert flown.way.down_at - flown.t < 1.0
    step(shown, 1.6)
    assert shown.loading is None and not shown.pet.isHidden()


def test_another_size_flies_on_in_the_room_there_is(qapp, window):
    shown = window()
    step(shown, 1.6)
    flown = shown.loading
    shown.resize(1000, 700)
    qapp.processEvents()
    assert flown.size() == shown.size() and flown.way.wide < loading.WIDE and not flown.trail
    shown.resize(620, 440)
    qapp.processEvents()
    assert flown.way is None and not shown.pet.isHidden()  # no room any more


def test_a_first_start_brings_it_beside_new_session_and_keeps_no_place(qapp, window, monkeypatch):
    kept = []
    monkeypatch.setattr(bitpet, "save_place", lambda *at: kept.append(at))
    shown = window()
    step(shown, 1.0)
    none = replace(snapshot(shown), sessions={}, team_states={}).with_marks(marks.Marks())
    shown.take(shown.store, none, False, "", more=True)
    step(shown, 4.5)
    assert shown.loading is None and shown.pet.speech[0] == main.NOTHING_YET and not kept
    bar = shown.canvas.bottom_hud
    assert abs(feet(shown)[1] - bar.mapTo(shown, QPoint(0, 0)).y()) <= 2
    assert abs(feet(shown)[0] - bar.mapTo(shown, bar.rect().center()).x()) < bar.width() / 4


def test_a_failure_stays_through_the_tries_and_bit_stands_on_it(qapp, window):
    shown = window()
    step(shown, 1.6)
    asked = []
    shown.poll = lambda: asked.append(True)
    flown = shown.loading
    flown.retry.disconnect()
    flown.retry.connect(shown.poll)
    shown.take(shown.store, None, False, "OSError: gone: C:\\Users\\you\\.claude")
    step(shown, 1.5)
    panel = flown.failure
    assert panel.isVisible() and panel.why.text().replace("\u200b", "") == flown.error
    box = shown.canvas.activity_hud
    assert panel.pos() == box.mapTo(shown, QPoint(0, 0)) and panel.width() == box.width()
    assert abs(feet(shown)[1] - panel.y()) <= 2 and panel.x() < feet(shown)[0] < panel.geometry().right()
    assert shown.canvas.top_hud.left.says("reading") == "Not read"
    panel.again.click()
    assert asked == [True] and not panel.again.isEnabled()
    shown.reading_told(SESSIONS_STEP, 1, 4)
    assert panel.isVisible()  # till it goes through
    shown.take(shown.store, None, False, "OSError: gone")
    assert flown.failure is panel and panel.again.isEnabled()
    shown.take(shown.store, snapshot(shown), False, "", more=True)
    assert flown.failure is None and shown.canvas.top_hud.left.says("reading") is None
    step(shown, 1.0)
    assert shown.loading is None


def test_an_update_found_meanwhile_is_told_once_bit_is_down(qapp, window):
    shown = window()
    step(shown, 1.6)
    shown.show_update("0.9.0", "uv tool upgrade tabmancer", defer_while_loading=True)
    assert shown._update_card is None
    shown.take(shown.store, snapshot(shown), False, "", more=True)
    step(shown, 0.5)
    assert shown._update_card is None
    step(shown, 4.0)
    assert shown._pending_update is None and shown._update_card is not None
    assert shown._update_card.telling().title == "tabmancer 0.9.0 is out"
    shown._update_card.put_away()
    assert shown._update_card is None


def test_only_what_moves_is_drawn_again(qapp, window):
    """The reading's thread shares the GIL with this one: a frame of the flight is a few small pieces."""
    shown = window()
    step(shown, 4.0)
    drawn = sum(r.width() * r.height() for r in shown.loading.drawn)
    assert 0 < drawn < 0.2 * shown.width() * shown.height()


def test_a_window_that_goes_for_good_in_the_middle_of_it_is_not_told(qapp):
    """While a window is being torn down its parent is a bare widget by then: nothing is asked of it."""
    bare = QWidget()  # never shown: it could not be drawn over
    flight = loading.Loading(bare, with_bit=False)
    flight.in_at, told = 0.0, []
    flight.landed.connect(lambda: told.append(1))
    flight.hideEvent(QHideEvent())
    assert not flight.down and not told and not flight.timer.isActive()
    flight.hush()
    bare.deleteLater()


@pytest.mark.parametrize("kind", ["spell", "call"])
@pytest.mark.parametrize("how", ["watched", "key", "resized", "quick", "at once", "failed"])
def test_the_spells_leave_every_head_there_and_it_on_its_floor(qapp, window, monkeypatch, kind, how):
    monkeypatch.setattr(loadspell, "LOOK", kind)
    shown = window()
    flown, space, snap = shown.loading, shown.teams.space, snapshot(shown)
    clock = [space.now()]
    space.now = lambda: clock[0]

    def on(seconds):
        for _ in range(round(seconds / STEP)):
            clock[0] += STEP
            step(shown, STEP)
            space.on_frame()
            space.grab()

    if how != "at once":
        on(1.2)
        for n, s in enumerate(snap.sessions.values(), 1):
            shown.reading_told(SESSIONS_STEP, n, 40, Read(s.session_id, s.project, n % 2 == 0))
            on(STEP)
        on(1.0)
        assert flown.souls
    if how == "failed":
        flown.failed("no")
        on(1.5)
        assert flown.down and not flown.souls
        return
    flown.first_read = None if how == "quick" else -1e9
    shown.take(shown.store, snap, False, "", more=True)
    assert shown.snap is snap
    if how != "at once":
        assert space.gathering is not None and any(space.hides(n) for n in space.space.alive())
        assert bool(space.gathering.souls) == (how != "quick")
        on(0.5)
    if how == "key":
        QTest.keyClick(shown.windowHandle(), Qt.Key.Key_Shift)
        assert space.gathering is None and not any(space.hides(n) for n in space.space.alive())
    elif how == "resized":
        shown.resize(1200, 800)
        qapp.processEvents()
    on(0.8)
    assert space.gathering is None and space.gathered(clock[0] + 1) == 1.0
    on(1.2)
    assert shown.loading is None and not shown.pet.isHidden()
