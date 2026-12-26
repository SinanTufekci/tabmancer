"""Live, the last hour (desktop/livehour.py, its lanes in livelanes.py): who has a lane and where, what is picked and how,
the answers in it, what the pointer is told, and what is painted when, on made-up sessions and a made-up hour. What the
hour is read from is test_lasthour. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QContextMenuEvent, QImage, QMouseEvent, QPainter, QRegion, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import lasthour as H
from tabmancer import teams
from tabmancer import viewmodel as VM
from tabmancer.asking import Asking, Option, Question
from tabmancer.desktop import listmotion, livehour, livelanes, look
from tabmancer.sessions import Exit, Session, Status

look.fonts_for_offscreen()
ACCENT = "#d97757"
NOW = datetime(2026, 12, 26, 15, 47).timestamp()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def running(sid: str, live: str, project: str = "", minutes: float = 0, **more) -> Session:
    return Session(session_id=sid, path=None, cwd=f"C:/work/{project or sid}", status=Status.RUNNING, exit=Exit.RUNNING,
                   live_state=live, last_active=datetime.now() - timedelta(minutes=minutes), **more)


def world(**changed):
    """The team shop (lead and api at work, tests needs your OK, docs rests), and alone: one whose turn is yours, one at
    work, one that rests."""
    crew = {"lead": running("lead-1", "busy", "shop"), "api": running("api-1", "busy", "shop"),
            "tests": running("tests-1", "blocked", "shop"), "docs": running("docs-1", "resting", "shop")}
    alone = [running("mine", "idle", turn_over=True, closing="Done. Shall I go on?"), running("busy", "busy"),
             running("rests", "idle", turn_over=True)]
    sessions = {s.session_id: s for s in (*crew.values(), *alone)}
    for sid, session in changed.items():
        sessions[sid.replace("_", "-")] = session
    shop = teams.new_team("shop", "C:/work/shop", "Add Stripe checkout", teams.parse_members("api: endpoints; tests: end to end; docs: how to pay"))
    states = {"shop": teams.TeamState(shop, {name: sessions[s.session_id] for name, s in crew.items()}, [])}
    return SimpleNamespace(sessions=sessions, team_states=states, hidden=set(), pinned=set(), armed={}, queued={}, session_tokens={})


def ago(minutes: float) -> float:
    return NOW - minutes * 60


def lane(session: str, *stretches, **more) -> H.Lane:
    return H.Lane(session, stretches=tuple(H.Stretch(ago(a), None if b is None else ago(b), state, words) for a, b, state, words in stretches), **more)


def the_hour(**more) -> H.Hour:
    lanes = [lane("lead-1", (80, 51, H.WORKING, "Read plan.md"), (13, None, H.WORKING, "Msg → api"), you=(ago(13),)),
             lane("api-1", (43, 22, H.WORKING, "Edit refunds.ts"), (17, None, H.WORKING, "Edit webhook.ts"),
                  acts=(H.Act(ago(16), ago(15), "Run the tests", "npm test", H.FAILED), H.Act(ago(9), ago(8), "Run the tests", "npm test", H.OK))),
             lane("tests-1", (38, None, H.NEEDS, "Run npx playwright install")), lane("docs-1"),
             lane("mine", (33, 4, H.WORKING, "Edit bucket.go"), (4, None, H.WAITING, "")), lane("busy", (19, None, H.WORKING, "Edit list.py")), lane("rests")]
    said = (H.Said(ago(30), "lead-1", "api-1", "Refunds next"), H.Said(ago(6), "api-1", "docs-1", "Please write it down"))
    return H.Hour(**{"at": NOW, "start": NOW - 3600, "lanes": {one.session: one for one in lanes}, "said": said} | more)


@pytest.fixture
def live(qapp):
    made = []

    def make(snap=None, hour=None, width=1376, height=794, **given) -> livehour.LiveHour:
        shown = livehour.LiveHour(ACCENT, **{"clock": lambda: 100.0, "wall": lambda: NOW} | given)
        shown.resize(width, height)
        shown.show()
        snap = snap or world()
        shown.set(snap, VM.visible(snap.sessions.values(), lambda _s: False, live=True))
        shown.set_hour(hour if hour is not None else the_hour())
        qapp.processEvents()
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def spot_of(shown: livehour.LiveHour, key: str, x: float) -> QPoint:
    return QPointF(x, shown.seen(shown.plan.spots[key].box).top() + 11).toPoint()


def mouse(shown, kind, at: QPoint, button=Qt.MouseButton.NoButton) -> QMouseEvent:
    return QMouseEvent(kind, QPointF(at), QPointF(shown.viewport().mapToGlobal(at)), button, button, Qt.KeyboardModifier.NoModifier)


def point(shown, at: QPoint) -> None:
    shown.mouseMoveEvent(mouse(shown, QEvent.Type.MouseMove, at))


# --- the lanes ----------------------------------------------------------------------------------------------


def test_each_open_session_has_a_lane_the_most_urgent_first_and_who_rested_is_a_face(live):
    shown = live()
    blocks = [block for block, _ in shown.plan.blocks]
    assert [block.key for block in blocks] == ["team:shop", "one:mine", "one:rests", "one:busy"]
    shop = blocks[0]
    assert [one.name for one in shop.lanes] == ["lead", "api", "tests"] and [one.name for one in shop.rested] == ["docs"]
    assert set(shown.keys) == {"docs-1", "lead-1", "api-1", "tests-1", "mine", "busy", "rests"}  # each can be picked


def test_nothing_jumps_while_it_is_open_and_the_next_time_it_is_sorted_anew(live, qapp):
    shown = live()
    snap = world(busy=running("busy", "blocked"))
    shown.set(snap, VM.visible(snap.sessions.values(), lambda _s: False, live=True))
    assert [block.key for block, _ in shown.goal.blocks][1:] == ["one:mine", "one:rests", "one:busy"]
    shown.hide()
    shown.show()
    qapp.processEvents()
    order = [block.key for block, _ in shown.goal.blocks]
    assert order.index("one:busy") < order.index("one:mine")


def test_many_whose_turn_was_yours_all_the_time_stand_side_by_side(live):
    for many in (livelanes.MANY - 1, livelanes.MANY):
        alone = {f"w{n}": running(f"w{n}", "idle", turn_over=True) for n in range(many)}
        hour = the_hour()
        lanes = dict(hour.lanes) | {key: lane(key, (90, None, H.WAITING, "")) for key in alone}
        shown = live(world(**alone), H.Hour(NOW, NOW - 3600, lanes))
        long = [block for block, _ in shown.plan.blocks if block.key == livelanes.LONG]
        assert [len(block.rested) for block in long] == ([many] if many == livelanes.MANY else [])
        assert set(alone) <= set(shown.keys)
        keys = [block.key for block, _ in shown.plan.blocks]
        assert not long or keys.index(livelanes.LONG) < keys.index("one:busy")


def test_opened_again_it_is_sorted_by_what_comes_in_then_not_by_what_it_knew(live):
    shown = live()
    shown.hide()
    shown.show()
    snap = world(busy=running("busy", "blocked"))
    shown.set(snap, list(snap.sessions.values()))
    order = [block.key for block, _ in shown.goal.blocks]
    assert order.index("one:busy") < order.index("one:mine")
    shown.set(world(), list(world().sessions.values()))
    assert [block.key for block, _ in shown.goal.blocks] == order


def test_two_alone_in_one_project_go_by_their_titles(live):
    snap = world(one=running("one", "busy", "web", title="Fix the login"), two=running("two", "busy", "web", title="Clean up"))
    shown = live(snap)
    assert {shown.lanes[key].name for key in ("one", "two")} == {"Fix the login", "Clean up"} and shown.lanes["busy"].name == "busy"


def test_an_empty_hour_and_no_session_at_all_can_be_drawn(live, qapp):
    empty = SimpleNamespace(sessions={}, team_states={}, hidden=set(), pinned=set(), armed={}, queued={}, session_tokens={})
    for snap, hour in ((empty, H.Hour()), (world(), H.Hour())):
        shown = live(snap, hour)
        for width in (1376, 846, 300, 60):
            shown.resize(width, 400)
            qapp.processEvents()
            assert not shown.grab().isNull()
        shown.step(1)
        shown.tick(1.0)


def test_twenty_that_rested_have_room_and_the_picked_one_is_always_among_the_faces():
    row = next(iter(rested_rows()))
    lanes = tuple(livelanes.Lane(row(n), livelanes.NOTHING, f"m{n}", "#46c2a5") for n in range(20))
    room = livelanes.room(846)
    made = livelanes.plan([livelanes.Block("team:big", (), lanes, "big")], room, "m19")
    shown = [key for key, spot in made.spots.items() if spot.r]
    assert len(shown) + made.more["team:big"] == 20 and "m19" in shown
    assert max(made.spots[key].box.right() for key in shown) < room.wide
    assert made.order == tuple(f"m{n}" for n in range(20))


def rested_rows():
    from tabmancer.desktop.listrows import Row

    yield lambda n: Row(f"m{n}", "session", (), 23, "idle", "resting", opened=True)


# --- the time -----------------------------------------------------------------------------------------------


def test_today_begins_at_the_hour_the_first_thing_was_done_an_hour_back_at_the_least():
    today = livelanes.SPANS[2]
    morning = datetime(2026, 12, 26, 9, 20).timestamp()
    assert livelanes.begins(today, NOW, morning) == datetime(2026, 12, 26, 9).timestamp()
    assert livelanes.begins(today, NOW, NOW - 600) == NOW - 3600
    assert livelanes.begins(today, NOW, NOW - 3 * 86400) == datetime(2026, 12, 26).timestamp()  # it goes on since then
    early = datetime(2026, 12, 26, 0, 10).timestamp()
    assert livelanes.begins(today, early, early - 60) == early - 3600
    assert livelanes.begins(livelanes.SPANS[0], NOW) == NOW - 900


def test_the_clock_says_round_times_that_have_room():
    hour = livelanes.Times(NOW - 3600, NOW, 100, 1000)
    assert [livelanes.clock(when) for when in livelanes.marks(hour)] == ["15:00", "15:15", "15:30", "15:45"]
    day = livelanes.marks(livelanes.Times(NOW - 15 * 3600, NOW, 100, 600))
    assert 2 <= len(day) <= 6 and all(datetime.fromtimestamp(when).minute == 0 for when in day)


def test_plus_and_minus_and_the_wheel_with_ctrl_change_the_time_in_sight(live):
    shown, told = live(), []
    shown.spanned.connect(told.append)
    QTest.keyClick(shown, Qt.Key.Key_Plus)
    assert shown.span.key == "15"
    QTest.keyClick(shown, Qt.Key.Key_Plus)
    QTest.keyClick(shown, Qt.Key.Key_Minus)
    at = QPointF(300, 300)
    shown.wheelEvent(QWheelEvent(at, at, QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                                 Qt.ScrollPhase.NoScrollPhase, False))
    assert told == ["15", "hour", "today"] and shown.span.key == "today"


def test_time_goes_on_by_a_pixel_and_once_a_minute_with_less_motion(live):
    now = [NOW]
    shown = live(wall=lambda: now[0])
    step = shown.times().step
    now[0] += step / 2
    shown.tick(1.0)
    assert shown.at == NOW
    now[0] += step
    shown.tick(1.1)
    assert shown.at == now[0]
    shown.set_motion("calm")
    was, now[0] = shown.at, now[0] + 30
    shown.tick(1.2)
    assert shown.at == was
    now[0] += 31
    shown.tick(1.3)
    assert shown.at == now[0]


# --- the pick ------------------------------------------------------------------------------------------------


def test_the_arrows_go_through_every_session_and_say_so(live):
    shown, told = live(), []
    shown.picked.connect(told.append)
    QTest.keyClick(shown, Qt.Key.Key_Home)
    for _ in range(len(shown.keys) + 2):
        QTest.keyClick(shown, Qt.Key.Key_Down)
    assert [key for n, key in enumerate(told) if n == 0 or told[n - 1] != key] == shown.keys[-len(told):] and shown.pick == shown.keys[-1]
    assert shown.accessibleDescription() == "busy, working"


def test_the_pick_stays_on_its_session_and_a_teams_key_picks_its_most_urgent(live):
    shown = live()
    assert shown.show_key("busy") and shown.pick == "busy"
    snap = world()
    del snap.sessions["mine"]
    shown.set(snap, list(snap.sessions.values()))
    assert shown.pick == "busy" and "mine" not in shown.keys
    assert shown.show_key(VM.TEAM_CARD + "shop") and shown.pick == "tests-1"
    assert not shown.show_key("nobody") and shown.pick == "tests-1"


def test_a_click_picks_a_double_click_opens_and_a_right_click_asks_for_the_menu(live):
    shown, opened, menus = live(), [], []
    shown.open_requested.connect(opened.append)
    shown.menu.connect(menus.append)
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=spot_of(shown, "api-1", 700))
    assert shown.pick == "api-1" and not opened
    QTest.mouseDClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=spot_of(shown, "api-1", 700))
    assert opened == ["api-1"]
    at = spot_of(shown, "mine", 60)
    shown.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, at, shown.viewport().mapToGlobal(at)))
    assert shown.pick == "mine" and menus == [shown.viewport().mapToGlobal(at)]
    shown.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Keyboard, QPoint(), QPoint()))
    assert len(menus) == 2


def test_a_key_of_the_window_is_not_kept(live, qapp):
    shown = live()
    for key in (Qt.Key.Key_H, Qt.Key.Key_Return, Qt.Key.Key_Space, Qt.Key.Key_Comma):
        event = __import__("PySide6.QtGui", fromlist=["QKeyEvent"]).QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
        shown.keyPressEvent(event)
        assert not event.isAccepted()


def test_who_needs_you_out_of_sight_is_called_at_the_edge_and_a_click_goes_there(live, qapp):
    shown = live(height=livelanes.TOP_WIDE + 60)
    shown.show_key("docs-1")
    shown.verticalScrollBar().setValue(0)
    shown.grab()
    (key, box), = shown.calls
    assert key == "tests-1" and box.top() > shown.room().top
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=box.center().toPoint())
    shown.grab()
    assert shown.pick == "tests-1" and not shown.calls


# --- a question's answers ---------------------------------------------------------------------------------------


def asking(token: str = "t1") -> Asking:
    return Asking(token, "tests-1", 0.0, (Question("Keep them apart, or drop them?", "Old ones", (Option("Keep them"), Option("Drop them"))),))


def test_a_question_has_its_answers_in_its_lane_and_one_click_gives_one(live):
    clock = [100.0]
    snap = world(tests_1=running("tests-1", "waiting", "shop", waits_for="input needed", asked="Old ones"))
    shown = live(snap, clock=lambda: clock[0])
    shown.asks = lambda: {"tests-1": asking()}
    shown.show_rows()
    spot = shown.plan.spots["tests-1"]
    assert spot.box.height() == livelanes.ROW + livelanes.ASKED
    boxes = [box.toRect() for box in livelanes.answers(spot.lane, shown.seen(spot.box), shown.room())]
    assert len(boxes) == 2 and all(0 < box.left() and box.right() < shown.viewport().width() for box in boxes)
    given = []
    shown.answer.connect(lambda asked, option: given.append((asked.token, option)))
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=boxes[1].center())
    assert not given  # they came to stand there this moment: the click was not for them
    clock[0] += 5
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=boxes[1].center())
    assert given == [("t1", 1)]
    QTest.mousePress(shown.viewport(), Qt.MouseButton.LeftButton, pos=boxes[0].center())
    shown.asks = lambda: {"tests-1": asking("t2")}  # another question by the time it is let go
    shown.show_rows()
    QTest.mouseRelease(shown.viewport(), Qt.MouseButton.LeftButton, pos=boxes[0].center())
    assert len(given) == 1


# --- what you missed -------------------------------------------------------------------------------------------


def missed() -> H.Away:
    return H.Away(ago(41), ago(1), (H.Missed("mine", ago(4), H.WAITING, "Rate limiting is in."), H.Missed("tests-1", ago(38), H.NEEDS),
                                    H.Missed("gone", ago(9), H.NEEDS), H.Missed("api-1", ago(20), H.NEEDS, still=False)))


def test_what_you_missed_is_told_once_with_bit_and_put_away(live):
    shown, bit, closed = live(hour=H.Hour()), [], []
    shown.bit_here.connect(bit.append)
    shown.away_closed.connect(lambda: closed.append(True))
    shown.set_hour(the_hour(away=missed()))
    assert [(one.key, one.words) for one in shown.missed[0]] == [
        ("mine", "is done"), ("tests-1", "waits for your OK, 38m"), ("api-1", "waited for your OK")]
    assert "mine" in dict(shown.told)
    assert shown.missed[1] == "2 messages" and bit == [True]
    where = dict(shown.told)
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=where["tests-1"].center().toPoint())
    assert shown.pick == "tests-1"
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton, pos=shown.cross.center().toPoint())
    assert closed == [True] and bit == [True, False] and shown.away_box(shown.room()).isEmpty()
    shown.set_hour(the_hour(away=missed(), at=NOW + 5))
    assert shown.away is None  # the same while away is not told again


def test_bit_is_not_in_the_line_while_something_else_shows_it(live, monkeypatch):
    shown, drawn, free = live(hour=the_hour(away=missed())), [], [False]
    shown.bit_free = lambda: free[0]
    monkeypatch.setattr(livehour.bitfine, "paint", lambda *_a, **_k: drawn.append(True))
    for motion in ("full", "off"):
        shown.set_motion(motion)
        for free[0] in (False, True):
            shown.tick(time.monotonic())
            drawn.clear()
            shown.grab()
            assert bool(drawn) == free[0], motion


def test_a_wait_that_just_began_says_no_time(live):
    away = H.Away(ago(41), ago(0), (H.Missed("tests-1", ago(0.5), H.NEEDS),))
    assert live(hour=the_hour(away=away)).missed[0][0].words == "waits for your OK"


def test_who_needs_you_is_named_before_one_that_is_done_and_without_a_name_there_is_no_line(live):
    alone = {f"n{n}": running(f"n{n}", "blocked") for n in range(12)}
    away = H.Away(ago(41), ago(1), (*(H.Missed(key, ago(20), H.NEEDS) for key in alone), H.Missed("mine", ago(4), H.WAITING)))
    shown = live(world(**alone), the_hour(away=away))
    told = [key for key, _ in shown.told]
    assert "mine" not in told and 2 <= len(told) < 12 and shown.told[-1][1].right() < shown.cross.left()
    away = H.Away(ago(41), ago(1), (H.Missed("mine", ago(30), H.WAITING), H.Missed("tests-1", ago(4), H.NEEDS)))
    hour = the_hour(away=H.Away(away.start, away.end, away.missed[::-1]))
    first = next(filter(None, (live(hour=hour, width=width).told for width in range(300, 900, 20))))  # as wide as the font wants it
    assert [key for key, _ in first] == ["tests-1"]
    none = live(hour=the_hour(away=away), width=250)
    assert not none.told and none.away_box(none.room()).isEmpty() and none.bit_box().isEmpty()


def test_a_short_while_or_one_that_goes_on_is_no_news(live):
    for away in (H.Away(ago(3), ago(1), missed().missed), H.Away(ago(41), None, missed().missed), H.Away(ago(41), ago(1)), None):
        hour = the_hour(away=away, said=())
        assert live(hour=hour).bit_box().isEmpty()


# --- the pointer ------------------------------------------------------------------------------------------------


def test_the_pointer_is_told_the_minute_or_who_it_is(live):
    shown = live()

    def told(key: str, x: float):
        point(shown, QPoint(5, 5))
        point(shown, spot_of(shown, key, x))
        assert shown.saying() is None  # not at once
        shown.tell_now()
        said = shown.saying()
        return None if said is None else said[0]

    at = shown.times().at
    said = told("api-1", at(ago(8)))
    assert said.title == "shop api" and said.when == "15:30 to now, 17 min"
    assert [line for line, _ in said.lines] == ["15:38  npm test  ✓", "15:31  npm test  failed"]
    assert told("api-1", at(ago(30))).title == "shop lead to shop api" and told("api-1", at(ago(30))).lines == (("Refunds next", False),)
    assert told("lead-1", at(ago(13))).lines == (("you wrote to it", False),)
    assert told("tests-1", at(ago(20))).lines[0][0] == "waits for your OK"
    assert told("busy", at(ago(40))) is None  # it rested
    who = told("mine", shown.room().face + 40)
    assert who.title == "mine" and any("Shall I go on?" in line for line, _ in who.lines)


@pytest.mark.parametrize("goes", ["out", "along"])
def test_the_card_goes_from_the_screen_with_the_pointer(live, qapp, goes):
    """It comes while the pointer rests: the next that is heard of the pointer may be that it is gone."""
    shown = live()
    at = spot_of(shown, "api-1", shown.times().at(ago(8)))
    point(shown, at)
    shown.tell_now()
    qapp.processEvents()
    card, painted = shown.box_told(), []
    assert not card.isEmpty()

    class Paints(QObject):
        def eventFilter(self, _one, event) -> bool:
            if event.type() == QEvent.Type.Paint:
                painted.append(event.region())
            return False

    paints = Paints()
    shown.viewport().installEventFilter(paints)
    if goes == "out":
        qapp.sendEvent(shown.viewport(), QEvent(QEvent.Type.Leave))
    else:
        point(shown, at + QPoint(30, 0))
    qapp.processEvents()
    again = QRegion()
    for region in painted:
        again += region
    assert (QRegion(card) - again).isEmpty()


def test_a_name_in_the_line_of_what_you_missed_lights_its_messages_at_once_or_not_at_all(live):
    said = (H.Said(ago(30), "mine", "api-1", "It is up"),)
    away = H.Away(ago(41), ago(2), (H.Missed("mine", ago(4), H.WAITING),))
    shown = live(hour=the_hour(said=said, away=away))

    def as_it_should_be() -> bool:
        before = shown.viewport().grab().toImage()
        shown.redraw()
        after = shown.viewport().grab().toImage()
        apart = [abs(a - b) for y in range(after.height()) for x in range(after.width()) if before.pixel(x, y) != after.pixel(x, y)
                 for a, b in zip(before.pixelColor(x, y).getRgb(), after.pixelColor(x, y).getRgb(), strict=True)]
        return max(apart, default=0) <= 3  # a round edge drawn through a clip is rounded another way

    assert as_it_should_be()
    key, box = shown.told[0]
    assert key == "mine"
    point(shown, box.center().toPoint())
    assert as_it_should_be()
    point(shown, QPoint(5, 5))
    assert as_it_should_be()


@pytest.mark.parametrize("height", [794, 260])
def test_the_card_of_one_that_asks_covers_neither_its_question_nor_its_answers(live, height):
    snap = world(tests_1=running("tests-1", "waiting", "shop", waits_for="input needed", asked="Old ones"))
    shown = live(snap, height=height)
    shown.asks = lambda: {"tests-1": asking()}
    shown.show_rows()
    for x in (60, shown.room().face + 60):
        point(shown, spot_of(shown, "tests-1", x))
        shown.tell_now()
        card, lane = shown.card_box(*shown.saying()[:2]), shown.seen(shown.plan.spots["tests-1"].box)
        assert lane.height() > livelanes.ROW and not card.intersects(lane.adjusted(0, 4, 0, -4))


def test_the_card_stays_inside_the_view():
    said = livelanes.Told("shop api", "15:30 to now", (("a very long command " * 9, True),) * 3, "#46c2a5")
    port = QRectF(0, 0, 500, 300)
    for x, y in ((1, 20), (499, 20), (250, 295), (499, 299)):
        box = livelanes.told_box(said, QPointF(x, y), port)
        assert port.contains(box) and not box.contains(QPointF(x, y))


# --- what moves ---------------------------------------------------------------------------------------------------


def test_a_message_flies_between_two_teams_and_its_line_stays_from_then_on(live, monkeypatch):
    clock, drawn = [100.0], []
    shown = live(clock=lambda: clock[0], wall=lambda: NOW + clock[0] - 100)
    monkeypatch.setattr(livelanes, "draw_letter", lambda _p, x, a, b, tint, quiet: drawn.append((a, b)))
    shown.grab()
    shown.redraw()
    shown.grab()
    before = len(drawn)
    hour = the_hour()
    shown.tell_of("api-1", "busy")
    shown.set_hour(H.Hour(NOW, NOW - 3600, hour.lanes, (*hour.said, H.Said(NOW, "api-1", "busy", "Can you take this?"))))
    drawn.clear()
    shown.grab()
    assert shown.notes and shown.notes[0].flies and len(drawn) == before  # it is on its way still
    clock[0] += livehour.LANDED - 0.01
    shown.go_on()
    clock[0] += 3
    shown.go_on()
    drawn.clear()
    shown.redraw()
    shown.grab()
    assert not shown.notes and len(drawn) == before + 1


def test_many_messages_in_one_minute_are_one_line_and_those_apart_are_not(live, monkeypatch):
    said = tuple(H.Said(ago(minutes) + n, "lead-1", "api-1", "") for minutes in (40, 20) for n in range(200))
    shown, drawn = live(hour=the_hour(said=said)), []
    monkeypatch.setattr(livelanes, "draw_letter", lambda _p, x, *_: drawn.append(x))
    shown.redraw()
    shown.grab()
    assert 2 <= len(drawn) <= 30 and max(drawn) - min(drawn) > 200


def test_where_they_are_too_many_only_the_picked_ones_and_the_pointers_have_lines(live, monkeypatch):
    said = tuple(H.Said(ago(1 + n * 0.29), a, b, "") for n in range(200)
                 for a, b in ((("lead-1", "api-1"), ("tests-1", "lead-1"), ("busy", "mine"))[n % 3],))
    shown, lines, notches = live(hour=the_hour(said=said)), [], []
    monkeypatch.setattr(livelanes, "draw_letter", lambda _p, x, a, b, *_: lines.append({a, b}))
    monkeypatch.setattr(livelanes, "draw_notch", lambda *_: notches.append(True))

    def drawn() -> int:
        lines.clear()
        notches.clear()
        shown.grab()
        return len({tuple(sorted(pair)) for pair in lines})

    shown.show_key("docs-1")
    shown.redraw()  # drawn before, unseen by the test
    assert drawn() == 0 and notches
    shown.show_key("lead-1")
    assert drawn() == 2 and notches
    point(shown, spot_of(shown, "busy", 60))
    assert drawn() == 3 and not notches
    shown.set_hour(the_hour())
    point(shown, QPoint(5, 5))
    assert drawn() and not notches  # few: each has its line


def test_in_a_narrow_view_the_names_have_the_room_they_need_up_to_a_fifth(live):
    assert livelanes.room(700).left == livelanes.room(700, longest=40).left < livelanes.room(700, longest=115).left
    assert livelanes.room(700, longest=900).left <= 700 * 0.2 + 8
    assert livelanes.room(1400, longest=900) == livelanes.room(1400)
    shown = live(width=700)
    assert shown.longest > 0


def test_a_narrow_view_has_room_for_the_line_only_when_there_is_one(live):
    shown = live(width=800)
    assert shown.room().small and shown.room().top == livelanes.TOP_WIDE
    shown.set_hour(the_hour(away=missed()))
    assert shown.room().top == livelanes.TOP_SMALL and shown.away_box(shown.room()).bottom() < shown.lanes_port().top()
    shown.put_away()
    assert shown.room().top == livelanes.TOP_SMALL  # nothing jumps
    shown.hide()
    shown.show()
    assert shown.room().top == livelanes.TOP_WIDE


def test_a_messages_ends_touch_no_word_of_a_bar(qapp):
    for a, b in ((40.0, 90.0), (90.0, 40.0)):
        image = QImage(20, 130, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("#000000"))
        p = QPainter(image)
        livelanes.draw_letter(p, 10, a, b, "#4db6a8")
        p.end()
        inked = {y for y in range(130) for x in range(20) if image.pixelColor(x, y) != QColor("#000000")}
        assert min(inked) > 45 and max(inked) < 85  # a line of words is 5 up and down from a lane's middle


def test_a_lane_that_grows_moves_the_others_there_and_not_with_less_motion(live):
    clock = [100.0]
    shown = live(clock=lambda: clock[0])
    was = shown.plan.spots["mine"].box.top()
    snap = world(tests_1=running("tests-1", "waiting", "shop", waits_for="input needed", asked="Old ones"))
    shown.set(snap, list(snap.sessions.values()))
    goal = shown.goal.spots["mine"].box.top()
    assert goal > was and shown.plan.spots["mine"].box.top() == was
    clock[0] += listmotion.MOVE / 2
    shown.go_on()
    assert was < shown.plan.spots["mine"].box.top() < goal
    clock[0] += listmotion.MOVE
    shown.go_on()
    assert shown.plan.spots["mine"].box.top() == goal
    shown.set_motion("calm")
    snap = world()
    shown.set(snap, list(snap.sessions.values()))
    assert shown.plan.spots["mine"].box.top() == was


def test_a_beat_draws_the_faces_whose_turn_it_is_and_the_picture_is_the_same(live, monkeypatch):
    shown, drawn = live(), []
    shown.grab()
    draw = type(shown).draw_face
    monkeypatch.setattr(type(shown), "draw_face", lambda self, p, seat, *more: (drawn.append(seat.key), draw(self, p, seat, *more)))
    shown.viewport().update()
    shown.grab()
    assert not drawn  # all as they were
    shown.due = {"api-1"}
    before = shown.grab().toImage()
    assert drawn == ["api-1"]
    shown.shots.clear()
    assert shown.grab().toImage() == before and set(drawn) == {seat.key for seat, _ in shown.moving}
    shown.set_motion("calm")
    drawn.clear()
    shown.grab()
    assert len(drawn) == len(shown.moving)


def test_a_beat_draws_no_lane_again(live, monkeypatch):
    shown = live()
    shown.grab()
    monkeypatch.setattr(livelanes, "draw_past", lambda *_: pytest.fail("a lane was drawn anew"))
    for n in range(40):
        shown.tick(time.monotonic() + n * 0.05)
        shown.grab()


def test_a_message_in_a_drawing_that_fails_leaves_no_painter_open(live, monkeypatch):
    shown = live()
    shown.redraw()
    with monkeypatch.context() as broken, pytest.raises(ZeroDivisionError):
        broken.setattr(livelanes, "draw_past", lambda *_: 1 / 0)
        shown.keep_still()
    shown.redraw()
    shown.keep_still()  # the picture can be drawn on again
    assert not shown.still.isNull()
