"""The first reading on the window (loading.py, landing.py): Tabmancer hangs there, lands, the faces wake, and it goes home."""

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
from tabmancer.desktop import bitpet, frame, landing, loading, main, teamgraph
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


def way(home=(60.0, 40.0)) -> landing.Dive:
    return landing.Dive(home, (750.0, 420.0), 330.0, 150.0, 1.0)


@pytest.mark.parametrize("told", [1.2, 1.6, 3.0, 9.0])
@pytest.mark.parametrize("home", [(60.0, 40.0), (1440.0, 40.0), (400.0, 860.0)])
def test_the_way_is_one_line_from_its_floor_down_to_where_it_lands_and_home(home, told):
    flown = way(home)
    flown.dive(told, (700.0, 450.0), home)
    lands = told + landing.DIVES
    assert flown.at(0.0) == home and flown.at(flown.down_at) == home
    assert all(math.dist(flown.at(lands + s), (700.0, 450.0)) < 1e-6 for s in (0.0, 0.5, landing.KNEELS + landing.STANDS - 0.01))
    assert flown.out_at == pytest.approx(lands + landing.KNEELS + landing.STANDS) and 0.7 <= flown.down_at - flown.out_at <= 1.35
    spots = [flown.at(i / 240) for i in range(round((flown.down_at + 0.2) * 240))]
    assert max(math.dist(a, b) for a, b in pairwise(spots)) < 26  # 240 a second: the dive is the fastest of it


def test_told_to_go_home_it_does_so_from_where_it_is():
    flown = way()
    before = flown.at(2.3)
    flown.land(2.3, (60.0, 40.0))
    assert math.dist(flown.at(2.3), before) < 1e-6 and flown.down_at - 2.3 < 1.4
    assert math.dist(flown.at(2.31), before) < 20  # at the speed it had


def test_what_comes_into_the_flame_makes_it_larger_up_to_a_point():
    flown = way()
    flares = [landing.pose(flown, 3.0, 1 - math.exp(-fed / loading.FILLS), 0.0)[0].flare for fed in (0, 30, 300, 5000)]
    assert flares == sorted(flares) and flares[1] > flares[0] + 0.2 and flares[-1] <= 2.0 + 1e-6


def test_it_never_hangs_there_like_a_picture():
    """However long the reading takes it does something small every few seconds, and none of it with a jump."""
    flown = way()
    ts = [2.5 + i / 30 for i in range(round(3 * landing.ACTS * 30))]
    poses = [landing.pose(flown, t, 0.5, 0.0)[0] for t in ts]
    for k in range(3):
        some = poses[round(k * landing.ACTS * 30):round((k + 1) * landing.ACTS * 30)]
        assert max(p.turn for p in some) - min(p.turn for p in some) > 40 or any(p.left.kind == "raise" for p in some)
    turned = [abs((b.turn - a.turn + 180) % 360 - 180) for a, b in pairwise(poses)]
    assert max(turned) < 40


# --- on the window ---------------------------------------------------------------------------------------------


def test_what_is_read_goes_into_the_flame_and_the_list_in_it_lands_and_the_faces_wake(qapp, window):
    shown = window()
    flown, space, snap = shown.loading, shown.teams.space, snapshot(shown)
    clock = [space.now()]
    space.now = lambda: clock[0]

    def on(seconds):
        for _ in range(round(seconds / STEP)):
            clock[0] += STEP
            step(shown, STEP)
            space.on_frame()

    top = shown.canvas.top_hud.left
    step(shown, 1.0)
    assert flown.way is not None and shown.pet.isHidden()
    for n in range(6):
        shown.reading_told(SESSIONS_STEP, n + 1, 9, Read(f"s{n}", "blog", n < 2))
        step(shown, 0.1)
    assert top.isVisible() and top.says("reading") == "Reading 6 of 9" and top.says("open") is None
    assert len(flown.souls) == 6 and not flown.grab().toImage().isNull()
    wide = top.width_then()
    step(shown, 1.4)
    assert flown.fed == 4 and len(flown.souls) == 2 and 0 < flown.full < 0.2  # the open ones go round it
    shown.reading_told(TEAMS_STEP, 0, 0)
    assert top.width_then() == wide
    shown.take(shown.store, snap, False, "", more=True)
    assert shown.snap is snap and top.says("open") is not None and top.says("reading") is None  # yours at once
    assert shown.loading is flown and shown.pet.isHidden() and space.gathered(clock[0]) == 0.0
    there = sorted(space.gathering.heads.values())
    assert there[0] - clock[0] <= 0.3 and there[-1] + landing.FORMS - clock[0] <= 1.0  # no longer than this for a face
    on(0.5)
    assert flown.blow is not None and not flown.souls and space.watched is not None  # the heads awake look at it
    on(0.6)
    assert space.gathering is None and not any(space.hides(n) for n in space.space.alive())
    on(0.6)
    assert flown.way.at(flown.t) == flown.way.rests  # it stands there a while
    on(2.2)
    assert shown.loading is None and not shown.pet.isHidden() and space.watched is None
    assert math.dist(flown_floor(shown), feet(shown)) < 3


def flown_floor(shown):
    spot = shown.pet.rest_spot()
    return spot.x(), spot.y()


def feet(shown):
    at = shown.pet.at
    return at.center().x(), at.bottom() + 1


@pytest.mark.parametrize("read", [0.1, 0.4, 0.6])
def test_a_quick_reading_has_its_landing_too_once_it_is_up(qapp, window, read):
    shown = window()
    step(shown, read)
    shown.take(shown.store, snapshot(shown), False, "", more=True)
    flown = shown.loading
    if read < 0.3:
        assert flown.down and not shown.pet.isHidden()  # not off its floor yet: it stays there
    else:
        assert flown.way.held_at < math.inf
    step(shown, 4.0)
    assert shown.loading is None and not shown.pet.isHidden()


@pytest.mark.parametrize("size", [(1500, 900), (1280, 720)])
@pytest.mark.parametrize("many", [0, 1, 300])
def test_it_lands_on_no_face_whatever_there_is(qapp, window, many, size):
    shown = window(*size)
    step(shown, 1.6)
    snap = snapshot(shown)
    one = next(s for s in snap.sessions.values() if s.cli == "claude")
    made = {f"s{n}": replace(one, session_id=f"s{n}", cwd=f"C:/work/p{n % 40}") for n in range(many)}
    shown.canvas_scope_changed(True)
    shown.take(shown.store, replace(snap, sessions=made, team_states={}).with_marks(marks.Marks()), False, "", more=True)
    flown, space = shown.loading, shown.teams.space
    assert flown.way.held_at < math.inf and 0 < flown.way.rests[0] < size[0] and 0 < flown.way.rests[1] < size[1]
    x, y = flown.wave.foot.toTuple()
    if 0 < many < 300:
        assert all(math.dist(space.to_screen(n.x, n.y).toTuple(), (x, y - 30)) > 30 for n in space.space.alive())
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
        step(shown, 1.7)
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
    assert not flown.souls and shown.canvas.top_hud.left.says("reading") == "Reading 2 of 9"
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
    assert flown.way.held_at == math.inf and flown.way.down_at - flown.t < 1.4
    step(shown, 1.8)
    assert shown.loading is None and not shown.pet.isHidden()


def test_another_size_hangs_in_the_room_there_is(qapp, window):
    shown = window()
    step(shown, 1.6)
    flown = shown.loading
    shown.resize(1000, 700)
    qapp.processEvents()
    assert flown.size() == shown.size() and flown.way.wide < loading.WIDE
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
    """The reading's thread shares the GIL with this one: a frame of it is a few small pieces."""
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


@pytest.mark.parametrize("how", ["key", "resized", "failed"])
def test_cut_short_every_head_is_there_and_it_goes_home(qapp, window, how):
    shown = window()
    flown, space, snap = shown.loading, shown.teams.space, snapshot(shown)
    clock = [space.now()]
    space.now = lambda: clock[0]
    step(shown, 1.2)
    for n in range(20):
        shown.reading_told(SESSIONS_STEP, n, 40, Read(f"s{n}", "blog", n % 2 == 0))
    step(shown, 0.3)
    assert flown.souls
    if how == "failed":
        flown.failed("no")
        step(shown, 1.6)
        assert flown.down and not flown.souls
        return
    shown.take(shown.store, snap, False, "", more=True)
    assert any(space.hides(n) for n in space.space.alive())
    clock[0] += 0.3
    step(shown, 0.3)
    space.on_frame()
    space.grab()
    if how == "key":
        QTest.keyClick(shown.windowHandle(), Qt.Key.Key_Shift)
    else:
        shown.resize(1200, 800)
        qapp.processEvents()
    assert space.gathering is None and not any(space.hides(n) for n in space.space.alive()) and space.gathered(clock[0] + 0.4) == 1.0
    step(shown, 2.0)
    assert shown.loading is None and not shown.pet.isHidden()
