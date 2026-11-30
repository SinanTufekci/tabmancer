"""The desktop window's team widget (the Orbit, desktop/teamgraph.py), offscreen on a made-up team with
a clock of the test's own. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import math
import os
from datetime import datetime, timedelta
from itertools import combinations

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QContextMenuEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import teams
from tabmancer import viewmodel as VM
from tabmancer.config import read_json
from tabmancer.desktop import look, teamgraph

look.fonts_for_offscreen()
T0 = datetime(2026, 1, 5, 10, 0)
COLOURS = {"lead": "#d97757", "api": "#56b6c2", "ui": "#98c379", "tests": "#e5c07b", "docs": "#c678dd",
           teams.YOU: look.TEXT, teams.TABMANCER: look.MUTED}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clock:
    def __init__(self) -> None:
        self.at = 100.0

    def __call__(self) -> float:
        return self.at


def member(name, state="idle", label="idle", tone="done", **more):
    return VM.MemberView(name, name == "lead", "", f"id-{name}", state, label, tone, model="sonnet", **more)


def team(*members, wires=(), peers=False):
    names = [m.name for m in members]
    return VM.TeamView("shop", "C:/work/shop", "", len(members), 0, list(members), list(wires), [],
                       peers=peers, lead=None if peers else ("lead" if "lead" in names else None))


def resting_team():
    return team(member("lead"), member("api"), member("ui"), member("tests"),
                wires=[{"from": "lead", "to": "api", "count": 2}, {"from": "api", "to": "lead", "count": 1}])


def busy_team():
    return team(member("lead", "working", "working", "working"), member("api"), member("ui"),
                member("tests", "needs-you", "needs you", "your-turn!", needs_you=True))


def said(*pairs):
    return [teams.Message(T0 + timedelta(seconds=k), a, b, f"message {k} from {a} to {b}")
            for k, (a, b) in enumerate(pairs)]


@pytest.fixture
def graph(qapp):
    made = []

    def make(compact=False, mode="full", words_over=None):
        clock = Clock()
        shown = teamgraph.TeamGraph(compact=compact, now=clock)
        shown.set_motion(mode)
        if words_over is not None:  # else as it comes: off
            shown.words_over = words_over
        shown.resize(380, 300) if compact else shown.resize(900, 560)
        shown.show()
        shown.clock = clock
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def test_motion_is_full_until_picked_and_calm_with_bit():
    assert teamgraph.motion() == "full"
    assert teamgraph.save_motion("off")
    assert read_json("config.json") == {"motion": "off"}
    assert teamgraph.motion() == "off"
    teamgraph.save_motion("full")
    from tabmancer.config import merge_json

    merge_json("config.json", mascot="calm")  # b in the dashboard calms Bit: the team widget too
    assert teamgraph.motion() == "calm"
    teamgraph.save_motion("off")
    assert teamgraph.motion() == "off"  # calm Bit never brings motion back
    merge_json("config.json", motion="sideways")
    assert teamgraph.saved_motion() == "full"


def test_how_a_member_is_drawn():
    assert teamgraph.standing(member("a", "needs-you", "needs you", "your-turn!", needs_you=True)) == "needs"
    assert teamgraph.standing(member("a", "waiting", "waiting for you", "your-turn")) == "needs"
    assert teamgraph.standing(member("a", "working", "working", "working")) == "working"
    assert teamgraph.standing(member("a", "limit", "◐ limit · 16:00", "to-continue")) == "stopped"
    assert teamgraph.standing(member("a", "idle", "idle", "done")) == "resting"  # open, done for now
    assert teamgraph.standing(member("a", "shell", "background command", "aside")) == "resting"
    assert teamgraph.standing(member("a", "done", "✓ done", "done")) == "closed"  # its session ended
    assert teamgraph.standing(member("a", "not-started", "not started", "done")) == "closed"


def test_the_first_look_flies_nothing_then_each_new_message_flies(graph):
    g = graph()
    old = said(("lead", "api"), ("api", "lead"))
    g.set(resting_team(), old, COLOURS)
    assert g.flights == []  # history stays put
    g.clock.at += 1
    new = [*old, teams.Message(T0 + timedelta(minutes=1), "lead", "ui", "Take the cart page"),
           teams.Message(T0 + timedelta(minutes=2), teams.YOU, "lead", "Ship it after the tests"),
           teams.Message(T0 + timedelta(minutes=3), teams.TABMANCER, "api", "continue"),
           teams.Message(T0 + timedelta(minutes=4), "lead", "stranger", "not ours")]
    g.set(resting_team(), new, COLOURS)
    assert [(f.sender, f.receiver, f.words) for f in g.flights] == [
        ("lead", "ui", "Take the cart page"), (teamgraph.YOU, "lead", "Ship it after the tests")]
    assert g.flights[0].colour == COLOURS["lead"]
    assert g.flights[1].start - g.flights[0].start == pytest.approx(teamgraph.STAGGER)  # one after another
    assert g.you  # you wrote: your corner is drawn
    g.set(resting_team(), new, COLOURS)
    assert len(g.flights) == 2  # the same messages read again fly once


def test_a_burst_flies_only_its_newest(graph):
    g = graph()
    g.set(resting_team(), [], COLOURS)
    burst = [teams.Message(T0 + timedelta(seconds=k), "lead", "api", f"step {k}") for k in range(10)]
    g.set(resting_team(), burst, COLOURS)
    assert [f.words for f in g.flights] == [f"step {k}" for k in range(4, 10)]


def test_calm_starts_them_together_and_off_flies_none(graph):
    calm = graph(mode="calm")
    calm.set(resting_team(), [], COLOURS)
    calm.set(resting_team(), said(("lead", "api"), ("api", "ui")), COLOURS)
    assert {f.start for f in calm.flights} == {calm.clock.at}
    off = graph(mode="off")
    off.set(resting_team(), [], COLOURS)
    off.set(resting_team(), said(("lead", "api")), COLOURS)
    assert off.lit(off.flights[0], off.clock.at) == 1.0  # its wire lights
    assert not off.frames.isActive() and not off.breaths.isActive()  # nothing moves
    lit_ms = (teamgraph.FLY_SECONDS + teamgraph.LIT_SECONDS) * 1000
    assert off.lights.isActive() and lit_ms <= off.lights.interval() <= lit_ms + 50  # one paint puts it out
    off.clock.at += teamgraph.FLY_SECONDS + teamgraph.LIT_SECONDS
    assert off.lit(off.flights[0], off.clock.at) == 0.0  # then goes out
    off.lights.stop()  # as when it fires: a single shot
    off.lights_out()
    assert not off.lights.isActive() and off.flights == []  # nothing lit is left: nothing more to paint
    calm.clock.at += teamgraph.FLY_SECONDS + 0.01  # landed: no frames, but its wire still lit a while
    calm.on_frame()
    assert not calm.frames.isActive() and calm.lights.isActive()
    assert calm.lights.interval() <= teamgraph.LIT_SECONDS * 1000 + 30


def test_the_clock_runs_only_while_something_moves(graph):
    g = graph()
    g.set(resting_team(), [], COLOURS)
    assert not g.frames.isActive() and not g.breaths.isActive()  # a resting team: no timer at all
    g.set(resting_team(), said(("lead", "api")), COLOURS)
    assert g.frames.isActive()  # a message on its way
    g.clock.at += teamgraph.FLY_SECONDS + teamgraph.GLOW_SECONDS + 0.01
    g.on_frame()
    assert not g.frames.isActive() and not g.breaths.isActive()  # landed and faded: stopped again


def test_breathing_ticks_slowly_and_never_while_hidden_or_calm(graph):
    g = graph()
    g.set(busy_team(), [], COLOURS)
    assert g.breaths.isActive() and not g.frames.isActive()
    assert g.breaths.interval() == teamgraph.BREATH_MS == 33 and g.frames.interval() == teamgraph.FRAME_MS == 16
    # precise: Windows' default timer ticks in steps of about 15.6 ms, and a message moved in uneven jumps
    assert g.breaths.timerType() == g.frames.timerType() == Qt.TimerType.PreciseTimer
    g.hide()
    assert not g.breaths.isActive()
    g.show()
    assert g.breaths.isActive()
    g.set_motion("calm")
    assert not g.breaths.isActive()  # calm: nothing breathes
    g.set_motion("full")
    g.window().showMinimized()
    QApplication.processEvents()
    g.wake()
    assert not g.breaths.isActive()


def test_a_member_who_joins_grows_in_and_the_others_make_room(graph):
    g = graph()
    g.set(resting_team(), [], COLOURS)
    g.grab()  # drawn once: where each stands
    before = dict(g.drawn)
    grown = team(*resting_team().members, member("docs"))
    g.set(grown, [], COLOURS)
    assert g.came == {"docs"} and g.frames.isActive()
    g.clock.at += teamgraph.MOVE_SECONDS / 2
    spots, _, grow = g.placed(g.clock.at)
    assert 0 < grow["docs"] < 1  # growing in
    assert spots["api"] != before["api"]  # on its way to its new place
    g.clock.at += teamgraph.MOVE_SECONDS
    spots, _, grow = g.placed(g.clock.at)
    assert grow["docs"] == 1 and spots == g.stands()[0]
    g.set(resting_team(), [], COLOURS)  # docs leaves: shrinks where it was
    assert "docs" in g.went


def test_hover_says_who_and_click_and_right_click_ask_the_window(graph):
    g = graph()
    view = busy_team()
    view.members[1].last = VM.MessageView(T0, "lead", "api", "Split the checkout endpoint")
    g.set(view, said(("lead", "api")), COLOURS)
    g.grab()
    spot = g.drawn["api"]
    words = g.words_at(spot)
    assert "api" in words and "idle" in words and "Split the checkout endpoint" in words
    clicked, menus = [], []
    g.member_clicked.connect(clicked.append)
    g.member_menu.connect(lambda name, _at: menus.append(name))
    QTest.mouseClick(g, Qt.MouseButton.LeftButton, pos=spot.toPoint())
    assert clicked == ["api"]
    QApplication.sendEvent(g, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, spot.toPoint(),
                                                g.mapToGlobal(spot.toPoint())))
    assert menus == ["api"]
    QTest.mouseClick(g, Qt.MouseButton.LeftButton, pos=QPoint(2, g.height() - 2))  # nothing there
    assert clicked == ["api"]
    QTest.mouseClick(g, Qt.MouseButton.LeftButton, pos=g.boxes["api"].center().toPoint())  # its words: it too
    assert clicked == ["api", "api"] and "Split the checkout endpoint" in g.words_at(g.boxes["api"].center())


def test_a_member_done_with_its_cache_kept_warm_says_till_when(graph, monkeypatch):
    """The wide picture writes it under the member, as the terminal's team view does; the compact one has
    no room (its label alone): hovering says it in both."""
    view = team(member("lead"), member("api", warm_until=datetime(2026, 11, 27, 14, 32)))
    drawn = []
    draw = QPainter.drawText

    def drawing(painter, *args):
        drawn.extend(a for a in args if isinstance(a, str))
        return draw(painter, *args)

    monkeypatch.setattr(QPainter, "drawText", drawing)
    for compact in (False, True):
        g = graph(compact=compact)
        g.set(view, [], COLOURS)
        drawn.clear()
        g.grab()
        assert ("idle · warm to 14:32" in drawn) is not compact and drawn.count("idle") == (2 if compact else 1)
        assert "idle · warm to 14:32" in g.words_at(g.drawn["api"])


def test_a_wire_says_how_much_it_carried(graph):
    g = graph()
    g.set(resting_team(), [], COLOURS)
    g.grab()
    middle = g.wire("api", "lead", g.drawn).pointAtPercent(0.5)
    assert "3 messages" in g.words_at(middle)  # both ways counted


def test_it_draws_in_each_motion_and_size(graph):
    for compact in (False, True):
        for mode in teamgraph.MOTIONS:
            g = graph(compact=compact, mode=mode)
            g.set(busy_team(), [], COLOURS, picked="api")
            g.set(busy_team(), said(("lead", "api"), (teams.YOU, "tests")), COLOURS, picked="api")
            g.clock.at += 0.5
            image = g.grab().toImage()
            assert image.width() > 0
            spot = g.drawn["tests"].toPoint()
            assert image.pixelColor(spot) != QColor(look.SUNKEN)  # the member is there
    empty = graph()
    assert empty.grab().toImage().width() > 0  # before anything is read: "Reading the team…"


def test_peers_have_no_middle(graph):
    g = graph()
    view = team(member("a"), member("b"), member("c"), peers=True)
    g.set(view, [], COLOURS)
    g.grab()
    centre = g.stands()[1]
    assert all((spot - centre).manhattanLength() > 40 for spot in g.drawn.values())
    assert isinstance(centre, QPointF)


def bubble_pixels(g):
    """How many pixels the bubbles' fill covers (nothing else in the picture is this colour)."""
    image = g.grab().toImage()
    want = QColor("#191919").rgb()
    return sum(image.pixel(x, y) == want for y in range(0, image.height(), 2) for x in range(0, image.width(), 2))


def test_a_bubble_shows_what_it_said_for_a_moment_once_it_lands(graph):
    g = graph(words_over=True)
    g.set(resting_team(), [], COLOURS)
    g.set(resting_team(), [teams.Message(T0, "lead", "ui", "Take the cart page")], COLOURS)
    flight = g.flights[0]
    assert g.bubbles(g.clock.at) == []  # on its way
    g.clock.at = flight.lands - 0.05
    before = bubble_pixels(g)
    g.clock.at = flight.lands + 0.5
    assert [(f.words, round(since, 2)) for f, since in g.bubbles(g.clock.at)] == [("Take the cart page", 0.5)]
    assert bubble_pixels(g) > before + 300  # drawn (counted on every other pixel each way)
    g.clock.at = flight.lands + teamgraph.BUBBLE_SECONDS
    assert g.bubbles(g.clock.at) == []
    assert bubble_pixels(g) <= before
    assert teamgraph.BUBBLE_SECONDS <= teamgraph.GLOW_SECONDS  # the glow's frames carry the bubble's


def test_one_bubble_a_member_the_newest(graph):
    for mode in ("full", "calm"):
        g = graph(mode=mode, words_over=True)
        g.set(resting_team(), [], COLOURS)
        g.set(resting_team(), [teams.Message(T0, "lead", "api", "first"),
                               teams.Message(T0 + timedelta(seconds=1), "ui", "api", "second"),
                               teams.Message(T0 + timedelta(seconds=2), "lead", "tests", "third")], COLOURS)
        g.clock.at = g.flights[-1].lands + 0.1
        assert sorted(f.words for f, _ in g.bubbles(g.clock.at)) == ["second", "third"], mode


def test_no_bubble_in_the_drawer_or_with_motion_off(graph):
    for g in (graph(compact=True, words_over=True), graph(mode="off", words_over=True)):  # even with it on
        g.set(resting_team(), [], COLOURS)
        g.set(resting_team(), said(("lead", "api")), COLOURS)
        g.clock.at = g.flights[0].lands + 0.1
        assert g.bubbles(g.clock.at) == []


def test_calm_paints_once_more_when_its_bubble_goes(graph):
    calm = graph(mode="calm", words_over=True)
    calm.set(resting_team(), [], COLOURS)
    calm.set(resting_team(), said(("lead", "api")), COLOURS)
    calm.clock.at = calm.flights[0].lands + 0.01
    calm.on_frame()
    assert not calm.frames.isActive()  # nothing moves in calm once landed
    gone_ms = (teamgraph.BUBBLE_SECONDS - 0.01) * 1000
    assert calm.lights.isActive() and gone_ms <= calm.lights.interval() <= gone_ms + 50
    quiet = graph(mode="calm")  # as it comes, no bubble: once more only when the glow goes
    quiet.set(resting_team(), [], COLOURS)
    quiet.set(resting_team(), said(("lead", "api")), COLOURS)
    quiet.clock.at = quiet.flights[0].lands + 0.01
    quiet.on_frame()
    glow_ms = (teamgraph.LIT_SECONDS - 0.01) * 1000
    assert quiet.lights.isActive() and glow_ms <= quiet.lights.interval() <= glow_ms + 50


def test_its_window_minimized_rests_it_and_back_wakes_it(qapp):
    """Minimized, its window hides it and its clock stops; back, it starts again. The window's own
    signals are followed too (no event filter left on a window), and out of sight it rests."""
    holder = QWidget()
    g = teamgraph.TeamGraph(now=Clock())
    g.setParent(holder)
    holder.resize(900, 560)
    g.resize(900, 560)
    holder.show()
    try:
        g.set(busy_team(), [], COLOURS)
        assert g.breaths.isActive() and g.watched is holder.windowHandle()
        holder.showMinimized()
        qapp.processEvents()
        assert not g.breaths.isActive()
        holder.showNormal()
        qapp.processEvents()
        assert g.breaths.isActive()
        g.move(2000, 0)  # out of its window's sight, as a panel behind another tab
        g.wake()
        assert not g.breaths.isActive()
    finally:
        holder.close()
        holder.deleteLater()
        qapp.processEvents()



def test_on_a_canvas_it_is_drawn_scaled_whole_as_high_as_its_width_asks(qapp):
    """The Preview's: laid out on its canvas, drawn scaled whole to its width between the floor and the most,
    the mouse taken back onto the canvas; without a canvas, as ever."""
    shown = teamgraph.TeamGraph(compact=True, now=Clock(), canvas=(340, 260))
    try:
        assert shown.hasHeightForWidth() and shown.minimumWidth() == 289 and shown.sizeHint().toTuple() == (340, 260)
        assert [shown.heightForWidth(w) for w in (200, 289, 340, 425, 510, 900)] == [221, 221, 260, 325, 390, 390]
        shown.set(resting_team(), [], COLOURS)
        shown.resize(425, 325)
        shown.show()
        shown.grab()
        assert shown.placing() == (0.0, 1.25)
        assert all(0 <= spot.x() <= 340 and 0 <= spot.y() <= 260 for spot in shown.drawn.values())
        spot = shown.drawn["api"]
        assert shown.member_at(shown.on_canvas(QPointF(spot.x() * 1.25, spot.y() * 1.25))) == "api"
        assert shown.on_widget(QRectF(10, 20, 40, 8)) == QRect(12, 25, 51, 10)
        for mode in ("full", "off"):  # the still picture (only breathing) and a frame drawn whole: both scaled
            shown.set_motion(mode)
            drawn = shown.grab().toImage()
            for member in shown.view.members:  # inside its ring, under its initial: its colour, dark
                spot, r = shown.drawn[member.name], shown.radius[member.name]
                assert drawn.pixelColor(round(spot.x() * 1.25), round((spot.y() + r * 0.6) * 1.25)) == \
                    shown.fill_of(member) != QColor(look.SUNKEN), (mode, member.name)
        shown.set_motion("full")
        lead = shown.drawn["lead"]
        at = QPoint(round(lead.x() * 1.25), round(lead.y() * 1.25))
        QTest.mouseMove(shown, at)  # the hover and the right-click taken back onto the canvas
        assert shown.cursor().shape() == Qt.CursorShape.PointingHandCursor
        menus = []
        shown.member_menu.connect(lambda name, _at: menus.append(name))
        QApplication.sendEvent(shown, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, at, shown.mapToGlobal(at)))
        assert menus == ["lead"]
        clicked = []
        shown.member_clicked.connect(clicked.append)
        QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=at)
        assert clicked == ["lead"]
        shown.set(busy_team(), [], COLOURS)  # the lead at work breathes: its rings drawn again, on the widget
        scales = []
        drawn_aura = shown.draw_aura
        shown.draw_aura = lambda p, *rest: (scales.append(p.transform().m11()), drawn_aura(p, *rest))
        shown.grab()  # only breathing: the still picture, the rings over it on the canvas too
        del shown.draw_aura
        assert scales and set(scales) == {1.25}
        asked = []
        shown.update = lambda *rect: asked.append(rect)
        shown.on_breath()
        del shown.update
        reach = shown.radius["lead"] + 3 + 18 * shown.sizes()[1] + 1  # as far as the glow or the pulse reaches
        assert asked and asked[0][0].contains(at) and asked[0][0].width() >= 2 * reach * 1.25
        shown.resize(700, 390)
        left, scale = shown.placing()
        assert scale == teamgraph.MOST_SCALE and left == (700 - 340 * 1.5) / 2  # wider: in the middle
    finally:
        shown.close()
        shown.deleteLater()
    plain = teamgraph.TeamGraph(compact=True)
    assert not plain.hasHeightForWidth() and plain.placing() == (0.0, 1.0) and plain.minimumWidth() == 180
    plain.deleteLater()


def test_members_stand_evenly_round_never_straight_over_or_under_the_lead():
    """Where the lead's words go, under it, and over it, no member stands: evenly round, turned off the
    up-down line as far as their number allows; four stand as the picture he picked has them."""
    for n in range(1, 9):
        angles = teamgraph.slot_angles(n)
        assert len(angles) == n
        if n > 1:
            gaps = [(b - a) % 360 for a, b in zip(angles, angles[1:] + angles[:1])]
            assert all(gap == pytest.approx(360 / n) for gap in gaps), n  # clockwise from the left, evenly
        off = min(abs(angle % 180 - 90) for angle in angles)  # from the up-down line
        assert off == pytest.approx(180 / n if n % 2 == 0 else 90 / n), n
    assert teamgraph.slot_angles(4) == [225, 315, 45, 135]  # top-left, top-right, bottom-right, bottom-left
    assert teamgraph.slot_angles(2) == [180, 0]


def test_the_order_round_the_lead_crosses_least_and_keeps_the_given_one_when_nothing_is_gained():
    assert teamgraph.ordered(["a", "b", "c", "d"], [("a", "c"), ("b", "d")]) == ["a", "b", "d", "c"]
    assert teamgraph.ordered(["a", "b", "c", "d"], [("a", "b"), ("c", "d")]) == ["a", "b", "c", "d"]  # nothing gained
    assert teamgraph.ordered(["a", "b", "c"], [("a", "c")]) == ["a", "b", "c"]  # three: each next to the others
    many = [f"m{k}" for k in range(teamgraph.MOST_ORDERED + 1)]
    assert teamgraph.ordered(many, [("m0", "m3")]) == many  # more than that: as given (the search grows fast)
    slots = [math.radians(angle) for angle in teamgraph.slot_angles(4)]
    arcs = [teamgraph.arc_ends(0, 2, 4, slots), teamgraph.arc_ends(1, 3, 4, slots)]
    assert arcs == [(0, 2), (3, 1)]  # both ways as long: over the top
    assert teamgraph.crossings(arcs, 4) == 1 and teamgraph.crossings([(0, 1), (2, 3), (0, 2)], 4) == 0


def crossed(p, q, steps=80) -> bool:
    """Whether two drawn wires cross (each walked in short straight steps)."""
    a = [p.pointAtPercent(k / steps) for k in range(steps + 1)]
    b = [q.pointAtPercent(k / steps) for k in range(steps + 1)]

    def side(u, v, w):
        return (v.x() - u.x()) * (w.y() - u.y()) - (v.y() - u.y()) * (w.x() - u.x())

    return any(side(a[i], a[i + 1], b[j]) * side(a[i], a[i + 1], b[j + 1]) < 0
               and side(b[j], b[j + 1], a[i]) * side(b[j], b[j + 1], a[i + 1]) < 0
               for i in range(steps) for j in range(steps))


def test_no_two_wires_cross_and_an_arc_between_members_goes_round_the_outside(graph):
    """a and c, b and d talk: given in the order a b c d, their arcs would cross; they stand side by side
    instead (a and c moving there), and no wire crosses another that does not share a member with it."""
    g = graph()
    spokes = [{"from": "lead", "to": name, "count": 1} for name in "abcd"]
    g.set(team(member("lead"), *(member(name) for name in "abcd"), wires=spokes), [], COLOURS)
    assert g.order == ["a", "b", "c", "d"]
    g.grab()
    talked = team(member("lead"), *(member(name) for name in "abcd"),
                  wires=[*spokes, {"from": "a", "to": "c", "count": 2}, {"from": "d", "to": "b", "count": 1}])
    g.set(talked, [], COLOURS)
    assert g.order == ["a", "b", "d", "c"] and g.frames.isActive() and not g.came  # two change places
    g.clock.at += teamgraph.MOVE_SECONDS / 2
    halfway = g.placed(g.clock.at)[0]
    assert halfway["c"] not in (g.was["c"], g.stands()[0]["c"])  # on its way
    g.clock.at += teamgraph.MOVE_SECONDS
    g.grab()
    wires = {pair: g.wire(*pair, g.drawn) for pair in g.pairs()}
    for (one, p), (other, q) in combinations(wires.items(), 2):
        if not set(one) & set(other):
            assert not crossed(p, q), (one, other)
    centre = g.ring[0]
    for a, b in (("a", "c"), ("b", "d")):
        middle = wires[(a, b)].pointAtPercent(0.5)
        chord = (g.drawn[a] + g.drawn[b]) * 0.5
        far = math.hypot((middle - centre).x(), (middle - centre).y())
        assert far > math.hypot((chord - centre).x(), (chord - centre).y()) + 20, (a, b)  # bowed out from the middle
        assert g.area().contains(middle)


ROSTER = [("lead", "working", "working", "working", {"context": 0.61}),
          ("api", "working", "working", "working", {"context": 0.51}),
          ("ui", "idle", "idle", "done", {"warm_until": datetime(2026, 11, 27, 14, 32), "context": 0.32}),
          ("tests", "needs-you", "needs you", "your-turn!", {"needs_you": True, "context": 0.79}),
          ("review", "idle", "idle", "done", {"cli": "agy"}),
          ("docs", "limit", "◐ limit · 16:00", "to-continue", {"context": 0.22}),
          ("infra", "done", "✓ done", "done", {}),
          ("db", "idle", "idle", "done", {})]


def roster(n):
    members = [member(name, state, label, tone, **more) for name, state, label, tone, more in ROSTER[:n + 1]]
    links = [("api", "ui"), ("ui", "tests"), ("api", "tests"), ("review", "api"), ("docs", "ui"), ("infra", "db")]
    names = {m.name for m in members}
    wires = [{"from": "lead", "to": m.name, "count": 2} for m in members[1:]]
    return team(*members, wires=[*wires, *({"from": a, "to": b, "count": 1} for a, b in links
                                           if a in names and b in names)])


@pytest.mark.parametrize("where", ["canvas", "wide", "narrow"])
def test_each_members_words_stay_in_the_picture_clear_of_the_rings_and_each_other(qapp, where):
    """The Preview's canvas, the Team panel and the narrow panel, one to seven members round the lead:
    every member's words are drawn, inside the picture over the line at the foot, on no ring and on no
    other member's words; fewer lines as the team grows (hovering says the rest)."""
    for n in range(1, 8):
        made = {"canvas": lambda: teamgraph.TeamGraph(compact=True, now=Clock(), canvas=(340, 260)),
                "wide": lambda: teamgraph.TeamGraph(now=Clock()),
                "narrow": lambda: teamgraph.TeamGraph(compact=True, now=Clock())}[where]()
        made.resize(*{"canvas": (340, 260), "wide": (900, 560), "narrow": (220, 300)}[where])
        made.show()
        try:
            view = roster(n)
            made.set(view, said(("lead", "api")), COLOURS)
            made.grab()
            area = made.area()
            lowest = area.bottom() - made.foot_height()
            assert set(made.boxes) == {m.name for m in view.members}, (where, n)
            for name, box in made.boxes.items():
                assert area.contains(box) and box.bottom() <= lowest + 1e-6, (where, n, name)
                for other, spot in made.drawn.items():  # the nearest point of the box is off the ring
                    near = QPointF(max(box.left(), min(spot.x(), box.right())), max(box.top(), min(spot.y(), box.bottom())))
                    assert math.dist(spot.toTuple(), near.toTuple()) >= made.radius[other], (where, n, name, other)
            for one, other in combinations(made.boxes, 2):
                assert not made.boxes[one].intersects(made.boxes[other]), (where, n, one, other)
            assert made.lines_kept(n) == ({"canvas": [3, 3, 3, 3, 2, 2, 1], "wide": [3] * 7, "narrow": [2] * 6 + [1]}
                                          [where][n - 1]), (where, n)
        finally:
            made.close()
            made.deleteLater()
    qapp.processEvents()


def test_the_line_at_the_foot_says_the_latest_message(graph, monkeypatch):
    """On the first look what was said last; then each message as it leaves, the one before fading out
    under it for a moment in full motion; calm swaps at once; another team starts with nothing."""
    drawn = []
    draw = QPainter.drawText
    monkeypatch.setattr(QPainter, "drawText", lambda painter, *args: (drawn.extend(a for a in args if isinstance(a, str)),
                                                                      draw(painter, *args))[1])
    g = graph()
    old = said(("lead", "api"), ("api", "ui"), ("api", "stranger"))
    g.set(resting_team(), old, COLOURS)
    assert [(s.sender, s.receiver, s.words, show) for s, show in g.caption(g.clock.at)] == [
        ("api", "ui", "message 1 from api to ui", 1.0)]  # the last between two of its members
    drawn.clear()
    g.grab()
    assert "api → ui  " in drawn and "message 1 from api to ui" in drawn
    burst = [*old, teams.Message(T0 + timedelta(minutes=1), "lead", "tests", "Run the suite"),
             teams.Message(T0 + timedelta(minutes=2), teams.YOU, "lead", "Ship it")]
    g.set(resting_team(), burst, COLOURS)
    assert [s.words for s, _ in g.caption(g.clock.at)] == ["message 1 from api to ui", "Run the suite"]
    assert [round(show, 3) for _, show in g.caption(g.clock.at)] == [1.0, 0.0]  # coming in
    g.clock.at += teamgraph.CAPTION_FADE / 2
    assert [round(show, 3) for _, show in g.caption(g.clock.at)] == [0.5, 0.5]
    g.clock.at += teamgraph.CAPTION_FADE / 2
    assert [(s.words, show) for s, show in g.caption(g.clock.at)] == [("Run the suite", 1.0)]
    g.clock.at += teamgraph.STAGGER  # the next leaves a moment later: yours, from your corner
    shown = g.caption(g.clock.at + 1)[-1][0]
    assert (shown.sender, shown.receiver, shown.words, shown.colour) == (teamgraph.YOU, "lead", "Ship it", look.TEXT)
    g.grab()
    assert g.you and g.foot().left() > g.drawn[teamgraph.YOU].x() + g.you_size()[0] / 2  # right of your corner
    calm = graph(mode="calm")
    calm.set(resting_team(), old, COLOURS)
    calm.set(resting_team(), burst, COLOURS)
    assert [(s.words, show) for s, show in calm.caption(calm.clock.at)] == [("Ship it", 1.0)]  # together, at once
    calm.clear()
    assert calm.caption(calm.clock.at) == []
    quiet = graph()
    quiet.set(resting_team(), [], COLOURS)
    assert quiet.caption(quiet.clock.at) == [] and not quiet.you


def test_only_the_breathing_members_are_drawn_over_a_still_picture_of_the_rest(graph):
    """Full motion with nothing flying: the still picture has everyone but the members at work or needing
    you; their rings and words are drawn once on a clear picture laid over their glows, and a breath draws
    only the glows. Both are drawn again only when something changes."""
    g = graph()
    g.set(busy_team(), [], COLOURS)  # the lead at work, tests needs you
    members, glows = [], []
    real_member, real_aura = g.draw_member, g.draw_aura
    g.draw_member = lambda p, member, *rest: (members.append(member.name), real_member(p, member, *rest))
    g.draw_aura = lambda p, member, *rest: (glows.append(member.name), real_aura(p, member, *rest))
    g.grab()
    assert sorted(members) == ["api", "lead", "tests", "ui"]  # each once: in the still picture or over it
    still, over = g.still.toImage(), g.over.toImage()
    for m in busy_team().members:
        spot = g.drawn[m.name]
        at = g.on_widget(QRectF(spot.x(), spot.y() + 0.6 * g.radius[m.name], 1, 1)).topLeft()
        fill = g.fill_of(m).name()
        if m.name in ("lead", "tests"):
            assert still.pixelColor(at).name() == look.SUNKEN.lower() and over.pixelColor(at).name() == fill, m.name
        else:
            assert still.pixelColor(at).name() == fill and over.pixelColor(at).alpha() == 0, m.name
    for name in ("lead", "tests"):  # their words are over the glows too, on their backing
        assert over.pixelColor(g.on_widget(g.boxes[name]).center()).alpha() > 0, name
    members.clear()
    glows.clear()
    g.clock.at += 0.4
    g.grab()
    assert members == [] and sorted(glows) == ["lead", "tests"]  # a breath: the glows alone
    shown = g.grab().toImage()
    for m in busy_team().members:  # the rings over the glows, as in the still picture for the rest
        spot = g.drawn[m.name]
        at = g.on_widget(QRectF(spot.x(), spot.y() + 0.6 * g.radius[m.name], 1, 1)).topLeft()
        assert shown.pixelColor(at).name() == g.fill_of(m).name(), m.name
    asked = []
    g.update = lambda *rect: asked.append(rect[0])
    g.on_breath()
    del g.update, g.draw_member, g.draw_aura
    scale = g.sizes()[1]
    for name in ("lead", "tests"):  # its words, and as far as its glow or its pulse reaches
        spot, reach = g.drawn[name], g.radius[name] + 3 + 18 * scale + 1
        aura = g.on_widget(QRectF(spot.x() - reach, spot.y() - reach, reach * 2, reach * 2))
        assert any(rect.contains(g.on_widget(g.boxes[name])) and rect.contains(aura) for rect in asked), name
    assert not any(rect.contains(g.drawn["ui"].toPoint()) for rect in asked)


def test_the_words_are_placed_once_a_view_not_each_breath(graph):
    """Placing the words measures each line and tries four places a member: done again when the view,
    the size or where anyone stands changes, not for each breath."""
    g = graph()
    g.set(busy_team(), [], COLOURS)
    placed = []
    real = g.placed_words
    g.placed_words = lambda spots, grow: (placed.append(1), real(spots, grow))[1]
    g.grab()
    for _ in range(3):
        g.clock.at += 0.3
        g.grab()
    assert placed == [1]
    g.set(team(member("lead", "working", "working", "working"), member("api", "limit", "◐ limit · 16:00", "to-continue"),
               member("ui"), member("tests", "needs-you", "needs you", "your-turn!", needs_you=True)), [], COLOURS)
    g.grab()
    assert placed == [1, 1] and any("limit" in words for words, *_ in g.words_made["api"][1])
    g.resize(700, 500)
    g.grab()
    assert len(placed) == 3


def test_without_words_over_the_line_at_the_foot_says_it_alone(graph, monkeypatch):
    """The switch for the wide picture's riders and bubbles, off as it comes (he picked the line at the
    foot alone): off, neither is drawn."""
    assert teamgraph.TeamGraph().words_over is False
    corners = []
    rounded = QPainter.drawRoundedRect
    monkeypatch.setattr(QPainter, "drawRoundedRect",
                        lambda painter, *args: (corners.append(args[1]), rounded(painter, *args))[1])
    for over in (True, False):
        g = graph()
        g.words_over = over
        g.set(resting_team(), [], COLOURS)
        g.set(resting_team(), said(("lead", "api")), COLOURS)
        g.clock.at += teamgraph.FLY_SECONDS / 2
        corners.clear()
        g.grab()
        assert (10 in corners) is over  # a rider's round ends
        g.clock.at = g.flights[0].lands + 0.1
        assert bool(g.bubbles(g.clock.at)) is over
        assert any("message 0 from lead to api" == s.words for s, _ in g.caption(g.clock.at))
