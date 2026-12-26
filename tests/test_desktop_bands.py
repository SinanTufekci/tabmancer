"""The Board as bands (desktop/bands.py, banddraw.py): one band a team across Waiting for you and Open now, what is to
be continued beside them; on made-up sessions. Skipped without the desktop extra."""

import importlib
import os
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from test_desktop_board import made, qapp, running, world  # noqa: F401

from tabmancer import viewmodel as VM
from tabmancer.asking import Asking, Option, Question
from tabmancer.desktop import banddraw, bands, listdraw, listmotion, table
from tabmancer.sessions import INPUT_NEEDED, Exit, Status

LEFT, SHOP = Qt.MouseButton.LeftButton, "team:shop"


def a_world(*more, **kind):
    snap = world(*more, **kind)
    snap.armed, snap.queued, snap.session_tokens = {}, {}, {}
    return snap


def asks(session: str, *options: str, token: str = "t1") -> Asking:
    question = Question("Old invoices without a customer?", "Old invoices",
                        tuple(Option(one, "") for one in options or ("Keep them apart", "Drop them")))
    return Asking(token, session, 0.0, (question,))


@pytest.fixture
def shown_bands(qapp):  # noqa: F811
    boards = []

    def make(snap, width=1300, high=760, asked=None):
        shown = bands.Bands("#d97757")
        shown.time, shown.waits = [100.0], dict(asked or {})
        for pane in shown.panes.values():
            pane.clock = lambda: shown.time[0]
        shown.asks = lambda: dict(shown.waits)
        shown.resize(width, high)
        shown.show()
        qapp.processEvents()
        shown.set(snap)
        qapp.processEvents()
        shown.time[0] += 5
        boards.append(shown)
        return shown

    yield make
    for shown in boards:
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def keys_of(shown) -> dict[str, list[str]]:
    return {name: [band.key for band in pane.bands] for name, pane in shown.panes.items()}


def seat_of(shown, session: str):
    pane = shown.across
    return next(seat for at, band in enumerate(pane.bands) for seat in pane.seats(band, pane.box(at)) if seat.key == session)


def buttons(shown) -> list[QPoint]:
    pane = shown.across
    return [box.center().toPoint() for at, band in enumerate(pane.bands)
            for _, _, box in banddraw.buttons(band, pane.box(at), pane.at)]


def test_a_team_is_one_band_and_each_face_stands_on_the_side_of_its_own_state(shown_bands):
    snap = a_world()
    snap.team_states["shop"].sessions["api"].live_state = "blocked"
    shown = shown_bands(snap)
    assert keys_of(shown) == {"across": ["asks", SHOP, "waits", "busy"], "continue": ["cut"], "done": []}
    expected = VM.board(VM.visible(snap.sessions.values(), lambda s: False), snap.team_states, snap.pinned)
    assert [(lane.key, lane.items, lane.count) for lane in shown.lanes] == [(lane.key, lane.items, lane.count) for lane in expected]
    at = shown.across.at
    assert at.waiting[0] < seat_of(shown, "api-1").at.x() < at.open[0] < seat_of(shown, "lead-1").at.x()
    assert seat_of(shown, "asks").at.x() < at.open[0] < seat_of(shown, "busy").at.x()
    assert shown.keys() == ["asks", SHOP, "waits", "busy", "cut"]  # as they are drawn


def test_the_arrows_go_down_the_bands_and_over_to_the_cards_beside(shown_bands):
    more = [made(f"cut{n}", VM.Status.CUT_OFF, minutes=6 + n, title=f"One more {n}") for n in range(5)]
    shown = shown_bands(a_world(*more))
    picked = []
    shown.picked.connect(picked.append)
    shown.move("waits")
    for key, to in ((Qt.Key.Key_Down, "busy"), (Qt.Key.Key_End, SHOP), (Qt.Key.Key_Down, SHOP), (Qt.Key.Key_Up, "busy"),
                    (Qt.Key.Key_Home, "asks"), (Qt.Key.Key_Right, "cut"), (Qt.Key.Key_Right, "cut")):
        QTest.keyClick(shown, key)
        assert shown.pick == to, key
    QTest.keyClick(shown, Qt.Key.Key_Left)
    assert shown.pick == "asks" and picked[-1] == "asks"
    shown.move(SHOP)
    QTest.keyClick(shown, Qt.Key.Key_Right)  # lands beside it, not on the first
    middle = shown.across.rect_of(SHOP).center().y()
    beside = min(shown.later.bands, key=lambda band: abs(shown.later.rect_of(band.key).center().y() - middle))
    assert shown.pick == beside.key != "cut"


def test_a_click_on_a_members_face_means_that_one_and_on_its_band_the_team(shown_bands):
    shown = shown_bands(a_world())
    picked, opened = [], []
    shown.picked.connect(picked.append)
    shown.open_requested.connect(opened.append)
    port, face = shown.across.viewport(), seat_of(shown, "api-1").at.toPoint()
    QTest.mouseClick(port, LEFT, pos=face)
    assert (shown.pick, shown.member, shown.meant()) == (SHOP, "api-1", "api-1") and picked[-1] == "api-1"
    QTest.mouseClick(port, LEFT, pos=shown.across.rect_of(SHOP).topLeft().toPoint() + QPoint(30, 12))
    assert (shown.pick, shown.member) == (SHOP, "")
    QTest.mouseDClick(port, LEFT, pos=face)
    assert opened == ["api-1"]


def test_a_click_on_an_answer_gives_it_and_nothing_else(shown_bands, qapp):  # noqa: F811
    snap = a_world(running("bill", "waiting", title="Bill them", waits_for=INPUT_NEEDED, asked="Old invoices"))
    shown = shown_bands(snap, asked={"bill": asks("bill")})
    given, port = [], shown.across.viewport()
    shown.answer.connect(lambda asked, option: given.append((asked.session_id, asked.token, option)))
    shown.move("busy")
    first, second = buttons(shown)
    QTest.mousePress(port, LEFT, pos=first)
    QTest.mouseRelease(port, LEFT, pos=first + QPoint(0, 60))  # slid off: nothing
    assert not given
    QTest.mouseClick(port, LEFT, pos=second)
    assert given == [("bill", "t1", 1)] and shown.pick == "busy"
    shown.given = lambda session: 1 if session == "bill" else -1
    shown.show_again()
    assert [shown.across.stands("bill", n) for n in (0, 1)] == ["off", "down"]
    QTest.mouseClick(port, LEFT, pos=first)  # on its way: no second answer
    assert len(given) == 1
    shown.given = lambda _session: -1
    shown.waits = {"bill": asks("bill", token="t2")}  # another question where the last one's buttons were
    shown.show_again()
    QTest.mouseClick(port, LEFT, pos=buttons(shown)[0])
    assert len(given) == 1
    shown.time[0] += table.DEAF + 0.01
    QTest.mouseClick(port, LEFT, pos=buttons(shown)[0])
    assert given[-1] == ("bill", "t2", 0)


def test_done_is_a_shelf_till_a_click_opens_it_and_its_heading_folds_it(shown_bands):
    shown = shown_bands(a_world())
    assert shown.shelf.isVisible() and not shown.over_with.isVisible()
    assert [band.key for band in shown.shelf.bands] == ["done", "old"] and "Done: 3" in shown.shelf.toolTip()  # with ui, on its team's band
    QTest.mouseClick(shown.shelf, LEFT)
    assert not shown.shelf.isVisible() and keys_of(shown)["done"] == ["done", "old"]
    shown.set(shown.snap)
    assert keys_of(shown)["done"] == ["done", "old"]  # a reading leaves it open
    shown.move("cut")
    QTest.keyClick(shown, Qt.Key.Key_Right)
    assert shown.pick == "done"
    QTest.mouseClick(shown.heads["done"], LEFT, pos=QPoint(20, 18))
    assert shown.shelf.isVisible() and keys_of(shown)["done"] == []


def test_a_heading_says_what_is_under_it_and_a_click_narrows_to_it(shown_bands):
    shown = shown_bands(a_world())
    narrowed = []
    shown.card.connect(narrowed.append)
    waiting, going = shown.heads["across"].titles
    assert (waiting.lane.count, going.lane.count) == (2, 3)
    assert (waiting.x, going.x) == (shown.across.at.waiting[0], shown.across.at.open[0])  # over their sides
    QTest.mouseClick(shown.heads["across"], LEFT, pos=QPoint(round(going.x) + 20, 18))
    QTest.mouseClick(shown.heads["continue"], LEFT, pos=QPoint(20, 18))
    assert narrowed == ["open", "continue"]


@pytest.mark.parametrize("width", [1700, 1130, 760, 560, 420])
def test_in_any_width_every_band_keeps_its_faces_and_answers_inside(shown_bands, qapp, width):  # noqa: F811
    snap = a_world(running("bill", "waiting", title="Bill them", waits_for=INPUT_NEEDED, asked="Old invoices"))
    shown = shown_bands(snap, width=width, asked={"bill": asks("bill", "Keep them apart", "Drop them", "Ask the customer")})
    pane = shown.across
    assert len(buttons(shown)) == 3
    for at, band in enumerate(pane.bands):
        box = pane.box(at)
        for seat in pane.seats(band, box):
            assert box.contains(seat.at) and seat.at.y() + seat.r <= box.bottom()
        for _, _, button in banddraw.buttons(band, box, pane.at):
            assert box.contains(button)
    assert seat_of(shown, "asks").at.x() < pane.at.open[0] < seat_of(shown, "busy").at.x()  # under its own heading
    assert (shown.boxes["continue"].y() > shown.boxes["across"].y()) is (width < bands.NARROW)  # under it, else beside
    assert not shown.grab().isNull()


def test_a_member_that_comes_to_wait_for_you_walks_over_and_the_bands_glide(shown_bands, qapp):  # noqa: F811
    snap = a_world()
    shown = shown_bands(snap)
    pane, before = shown.across, seat_of(shown, "api-1").at.x()
    snap.team_states["shop"].sessions["api"].live_state = "blocked"
    shown.set(snap)
    assert pane.glide is not None and pane.glide.faces["api-1"].x() == before
    shown.time[0] += listmotion.MOVE / 2
    pane.grab()
    assert seat_of(shown, "api-1").at.x() < pane.spots["api-1"][0].at.x() < before  # on its way
    shown.time[0] += listmotion.MOVE
    pane.go_on()
    assert pane.glide is None
    shown.set_motion("off")
    snap.team_states["shop"].sessions["api"].live_state = "busy"
    shown.set(snap)
    assert pane.glide is None  # there at once


def ago(minutes: int) -> datetime:
    return datetime.now() - timedelta(minutes=minutes, seconds=5)


def words_of(shown) -> list[str]:
    """What is written in the bands across, as it is drawn."""
    said, real = [], listdraw.say

    def say(p, x, mid, words, *rest, **more):
        said.append(words)
        return real(p, x, mid, words, *rest, **more)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(listdraw, "say", say)
        patch.setattr(banddraw, "say", say)
        shown.across.redraw()
        shown.across.grab()
    return said


def test_each_that_waits_says_how_long_it_has_and_the_longest_stands_first(shown_bands):
    snap = a_world(running("long", "idle", title="Waits longest", since=ago(50)), running("old", "blocked", title="Needs", since=ago(25)))
    snap.sessions["asks"].since, snap.sessions["waits"].since, snap.sessions["busy"].since = ago(3), ago(12), ago(77)
    crew = snap.team_states["shop"].sessions
    crew["lead"].live_state = crew["api"].live_state = "blocked"
    crew["lead"].since, crew["api"].since = ago(4), ago(15)
    shown = shown_bands(snap)
    assert keys_of(shown)["across"] == ["old", SHOP, "asks", "long", "waits", "busy"]
    assert shown.keys()[:5] == ["old", SHOP, "asks", "long", "waits"]  # the keys go as they are drawn
    band = next(band for band in shown.across.bands if band.key == SHOP)
    assert [head.name for head in band.row.heads[:2]] == ["api", "lead"] and seat_of(shown, "api-1").at.y() < seat_of(shown, "lead-1").at.y()
    assert [words for words in words_of(shown) if words.startswith("· ")] == ["· 25m", "· 15m", "· 4m", "· 3m", "· 50m", "· 12m"]
    assert "api: " in band.tip and " · 15m" in band.tip and " · 12m · " in shown.cards["waits"].tip
    snap.sessions["waits"].since = ago(0)
    shown.set(snap)
    assert "· 12m" not in words_of(shown) and "· 0m" not in words_of(shown)


def test_a_minute_more_draws_only_the_bands_it_is_about(shown_bands):
    snap = a_world()
    snap.sessions["waits"].since = ago(12)
    shown = shown_bands(snap)
    shown.grab()
    snap.sessions["waits"].since = ago(13)
    shown.set(snap)
    assert shown.across.stale == {"waits"} and shown.across.glide is None


def test_a_reading_that_says_nothing_new_draws_nothing_and_a_beat_only_faces(shown_bands, qapp):  # noqa: F811
    snap = a_world()
    shown = shown_bands(snap)
    shown.grab()
    drawn = []
    shown.across.draw_words = lambda p, band, box: drawn.append(band.key)
    shown.set(snap)
    shown.tick(1.0)
    qapp.processEvents()
    assert not drawn and shown.across.stale == set()
    shown.move("busy")
    shown.across.grab()
    assert set(drawn) == {"asks", "busy"}  # the one picked before, and the one now


def test_bit_finds_a_bands_side_and_its_top(shown_bands):
    shown = shown_bands(a_world())
    pane = shown.across
    left = pane.mapToGlobal(QPoint(0, 0)).x()
    assert shown.place_of("asks").x() == left + round(pane.at.waiting[0])
    assert shown.place_of("busy").x() == left + round(pane.at.open[0])
    assert shown.edge_of("busy") == pane.viewport().mapToGlobal(QPoint(0, round(pane.rect_of("busy").top()))).y()
    assert shown.picture_of("busy").width() <= round(pane.at.open[1]) + 1
    assert shown.place_of("done").width() == shown.shelf.width() and shown.edge_of("done") is None  # on the shelf


def test_with_nobody_open_a_line_says_so_and_what_opens_one(shown_bands):
    snap = a_world()
    shown = shown_bands(snap)
    shown.set(snap, [])  # filtered out
    assert shown.across.bands == [] and shown.across.none == "Nobody open in what is shown."
    snap.sessions = {key: replace(one, exit=Exit.CLEAN, status=Status.DONE, live_state="") for key, one in snap.sessions.items()}
    snap.team_states = {}
    shown.set(snap, [])
    assert shown.across.none == "Nobody is open. n opens a new session, T goes to the teams."
    shown.time[0] += 5
    shown.across.go_on()  # the bands are gone
    said = shown.across.viewport().grab().toImage()
    shown.across.say_none("")
    assert shown.across.viewport().grab().toImage() != said  # it is there to be read
    shown.set(snap)
    assert shown.across.bands == [] and shown.across.none.endswith(", Enter opens the one you pick.")
