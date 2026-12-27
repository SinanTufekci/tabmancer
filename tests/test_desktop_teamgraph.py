"""The desktop window's team widget (the Orbit, desktop/teamgraph.py), offscreen on a made-up team with
a clock of the test's own. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import math
import os
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import combinations, pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QContextMenuEvent, QPainter, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import facemarks, teams, teamwords
from tabmancer import viewmodel as VM
from tabmancer.config import read_json
from tabmancer.desktop import look, pixelflow, poses, teamgraph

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


def close(one, other):
    """The same colour but for a head's shading, from light at its top to a little darker at its foot."""
    return all(abs(a - b) <= 16 for a, b in zip(one.getRgb(), other.getRgb(), strict=True))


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

    def make(compact=False, mode="full", words_over=None, panel=False):
        clock = Clock()
        shown = teamgraph.TeamGraph(compact=compact, now=clock, panel=panel)
        shown.set_motion(mode)
        if words_over is not None:  # else as it comes: off
            shown.words_over = words_over
        if panel:  # the Preview's: as high as a team of four asks at this width
            shown.resize(600, 300 + round(teamgraph.PANEL_FOOT))
        else:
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
    assert teamgraph.standing(member("a", "waiting", "waiting for you", "your-turn")) == "waiting"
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
    assert off.flights[0].flow is None
    lit_ms = teamgraph.LIT_SECONDS * 1000
    assert off.lights.isActive() and lit_ms <= off.lights.interval() <= lit_ms + 50  # one paint puts it out
    off.clock.at += teamgraph.LIT_SECONDS
    assert off.lit(off.flights[0], off.clock.at) == 0.0  # then goes out
    off.lights.stop()  # as when it fires: a single shot
    off.lights_out()
    assert not off.lights.isActive() and off.flights == []  # nothing lit is left: nothing more to paint
    assert all(f.flow.still for f in calm.flights) and not calm.frames.isActive()  # one still body each: no frames at all
    assert calm.lights.interval() == pytest.approx(pixelflow.STILL * 1000, abs=50)  # one paint takes them away
    picture = calm.grab().toImage()
    calm.clock.at += pixelflow.STILL + 0.01
    calm.lights.stop()
    calm.lights_out()
    assert calm.grab().toImage() != picture and not any(body.boxes for _, body in calm.bodies(calm.drawn, calm.clock.at))
    assert not calm.frames.isActive() and calm.lights.isActive()  # its wire still lit a while
    assert calm.lights.interval() <= teamgraph.LIT_SECONDS * 1000 + 30


def middle(boxes):
    left, top, right, bottom = boxes[0]
    return QPointF((left + right) / 2, (top + bottom) / 2)


@pytest.mark.parametrize("a, b", [("lead", "api"), ("api", "lead"), ("tests", "ui"), (teams.YOU, "lead")])
@pytest.mark.parametrize("width", [600, 150])
def test_a_message_goes_as_small_squares_from_the_one_to_the_other(graph, width, a, b):
    g = graph(panel=True)
    g.resize(width, g.heightForWidth(width))
    before = said((teams.YOU, "ui"))
    g.set(resting_team(), before, COLOURS)
    g.set(resting_team(), [*before, teams.Message(T0 + timedelta(minutes=1), a, b, "Take the cart page")], COLOURS)
    flight = g.flights[0]
    spots, seen = g.stands()[0], []
    while g.clock.at < flight.end:
        g.clock.at += 0.05
        for _, body in g.bodies(spots, g.clock.at):
            seen += [middle([box]) for box in body.boxes]
            assert all(square.side <= 3 for square in (*body.under, *body.over))  # light: pixels of 2, nothing larger
    away = [math.dist(at.toTuple(), spots[a].toTuple()) for at in (seen[0], seen[-1])]
    assert away[0] < away[1] and math.dist(seen[-1].toTuple(), spots[b].toTuple()) < g.radius[b] + 14
    g.on_frame()
    assert g.bodies(spots, g.clock.at) == []


def test_its_words_are_said_where_it_is(graph):
    g = graph(panel=True)
    g.set(resting_team(), [], COLOURS)
    g.set(resting_team(), said(("lead", "api")), COLOURS)
    g.clock.at = (g.flights[0].leaves + g.flights[0].lands) / 2
    (_, body), = g.bodies(g.stands()[0], g.clock.at)
    assert "message 0 from lead to api" in g.words_at(middle(body.boxes))


def test_the_clock_runs_only_while_something_moves(graph):
    g = graph()
    g.set(resting_team(), [], COLOURS)
    assert not g.frames.isActive() and not g.breaths.isActive()  # a resting team: no timer at all
    g.set(resting_team(), said(("lead", "api")), COLOURS)
    assert g.frames.isActive()  # a message on its way
    g.clock.at = max(g.flights[0].end, g.flights[0].lands + teamgraph.GLOW_SECONDS) + 0.01
    g.on_frame()
    assert not g.frames.isActive() and not g.breaths.isActive()  # landed and faded: stopped again


def test_breathing_ticks_slowly_and_never_while_hidden_or_calm(graph):
    g = graph()
    g.set(busy_team(), [], COLOURS)
    assert g.breaths.isActive() and not g.frames.isActive()
    assert g.breaths.interval() == teamgraph.BREATH_MS == 66 and g.frames.interval() == teamgraph.FRAME_MS == 16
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
    for compact, panel in ((False, False), (True, False), (False, True)):
        for mode in teamgraph.MOTIONS:
            g = graph(compact=compact, mode=mode, panel=panel)
            g.set(busy_team(), [], COLOURS, picked="api")
            g.set(busy_team(), said(("lead", "api"), (teams.YOU, "tests")), COLOURS, picked="api")
            g.clock.at += 0.5
            image = g.grab().toImage()
            assert image.width() > 0
            spot = g.drawn["tests"].toPoint()
            assert image.pixelColor(spot) != QColor(g.ground())  # the member is there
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
    """The one said last."""
    for mode in ("full", "calm"):
        g = graph(mode=mode, words_over=True)
        g.set(resting_team(), [], COLOURS)
        g.set(resting_team(), [teams.Message(T0, "ui", "api", "first"),
                               teams.Message(T0 + timedelta(seconds=1), "lead", "api", "second"),
                               teams.Message(T0 + timedelta(seconds=2), "lead", "tests", "third")], COLOURS)
        g.clock.at = max(f.lands for f in g.flights) + 0.1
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



def test_the_preview_picture_is_laid_out_at_its_width_as_high_as_that_asks(qapp, monkeypatch):
    """The Preview's (panel): laid out at the panel's own width, its words at the window's size, never
    scaled; as high as the Orbit asks for that width (a line for two others or fewer), or the Rows where
    it is too narrow; on the Preview's card; the mouse on it as drawn."""
    monkeypatch.setattr(facemarks, "of", lambda key: facemarks.PLAIN)  # no mark where the colour is looked at
    shown = teamgraph.TeamGraph(now=Clock(), panel=True)
    try:
        assert shown.hasHeightForWidth() and shown.minimumWidth() == teamgraph.PANEL_LEAST and shown.compact
        assert not shown.small and shown.heightForWidth(400) == 120  # nothing read yet
        shown.set(resting_team(), [], COLOURS)
        foot = teamgraph.PANEL_FOOT
        assert [shown.heightForWidth(w) for w in (400, 600, 760, 900)] == [250 + foot, 300 + foot, 380 + foot,
                                                                          380 + foot]
        assert shown.sizeHint().toTuple() == (340, shown.heightForWidth(340))
        shown.resize(600, shown.heightForWidth(600))
        shown.show()
        drawn = shown.grab().toImage()
        assert shown.panel_now().kind == "orbit" and not shown.rows and shown.lines_kept(3) == 2
        assert drawn.pixelColor(1, 1) == QColor(look.CARD) == QColor(shown.ground())
        assert all(0 <= s.x() <= 600 and 0 <= s.y() <= shown.height() - foot for s in shown.drawn.values())
        for mode in ("full", "off"):  # the still picture (only breathing) and a frame drawn whole: as laid out
            shown.set_motion(mode)
            drawn = shown.grab().toImage()
            for one in shown.view.members:  # its head, under its face: its colour
                spot, r = shown.drawn[one.name], shown.radius[one.name]
                here = drawn.pixelColor(round(spot.x() - r * 0.2), round(spot.y() + r * 0.6))
                assert close(here, shown.fill_of(one)) and not close(here, QColor(look.CARD)), (mode, one.name)
        shown.set_motion("full")
        lead = shown.drawn["lead"].toPoint()
        QTest.mouseMove(shown, lead)
        assert shown.cursor().shape() == Qt.CursorShape.PointingHandCursor
        menus, clicked = [], []
        shown.member_menu.connect(lambda name, _at: menus.append(name))
        shown.member_clicked.connect(clicked.append)
        QApplication.sendEvent(shown, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, lead, shown.mapToGlobal(lead)))
        QTest.mouseClick(shown, Qt.MouseButton.LeftButton, pos=lead)
        assert menus == clicked == ["lead"]
        asked = []
        shown.set(busy_team(), [], COLOURS)
        shown.grab()
        shown.update = lambda *rect: asked.append(rect)
        shown.on_breath()
        del shown.update
        reach = shown.radius["lead"] + 2 + 12 + 1  # as far as the glow or the pulse reaches
        assert asked and asked[0][0].contains(lead) and asked[0][0].width() >= 2 * reach
        grown = team(member("lead"), *(member(name) for name in ("a", "b", "c", "d", "e", "f")))
        shown.set(grown, [], COLOURS)  # seven: a little higher for the width
        assert shown.heightForWidth(600) == round(600 * 0.56 + foot)
        pair = team(member("lead"), member("api"), member("ui"))
        shown.set(pair, [], COLOURS)  # the lead and two others: a line
        assert shown.heightForWidth(600) == teamgraph.ORBIT_LINE + foot
    finally:
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


LONG = [("lead", "working", "working", "working", {"context": 0.39}),
        ("checkout-frontend", "idle", "idle", "done", {"context": 0.22}),
        ("payments-api", "working", "background command: uv run pytest -q tests/integration", "working",
         {"context": 0.61}),
        ("integration-tests", "needs-you", "needs you: allow Bash(docker compose up)", "your-turn!",
         {"needs_you": True, "context": 0.47}),
        ("docs-and-release-notes", "idle", "idle", "done", {"cli": "agy"}),
        ("infra-terraform", "limit", "at its limit: resets 18:00", "to-continue", {"context": 0.88}),
        ("data-pipeline-migrations", "working", "working", "working", {}),
        ("search-indexer", "not-started", "closed", "done", {})]


def long_team(n):
    """n members with long made-up names and long state words; the lead talks to each, two pairs too."""
    members = [member(name, state, label, tone, **more) for name, state, label, tone, more in LONG[:n]]
    names = {m.name for m in members}
    links = [("payments-api", "integration-tests"), ("checkout-frontend", "payments-api"),
             ("data-pipeline-migrations", "search-indexer")]
    wires = [{"from": "lead", "to": m.name, "count": 2} for m in members[1:]]
    return team(*members, wires=[*wires, *({"from": a, "to": b, "count": 1} for a, b in links
                                           if a in names and b in names)])


def standing_clear(g, plan, width, band) -> list:
    """What a member's words in a laid-out picture meet (the test's own reading): another's words, a ring, a
    wire between two others (members' words only), the picture's edge, or their member left behind; rings
    on rings."""
    met = []
    rings = {name: (spot, plan.radius[name]) for name, spot in plan.spots.items() if name != teamgraph.YOU}
    for (one, (a, ra)), (other, (b, rb)) in combinations(rings.items(), 2):
        if math.dist(a.toTuple(), b.toTuple()) < ra + rb + 4:
            met.append(("rings", one, other))
    boxes = {name: box for name, (box, _) in plan.words.items()}
    for (one, box), (other, its) in combinations(boxes.items(), 2):
        if box.intersects(its.adjusted(-1, -1, 1, 1)):  # touching too: a pixel apart at least
            met.append(("words", one, other))
    for name, box in boxes.items():
        if box.left() < 1 or box.right() > width - 1 or box.top() < 1 or box.bottom() > band:
            met.append(("edge", name))
        if name not in plan.rows and not box.left() <= plan.spots[name].x() <= box.right():  # a row: beside it
            met.append(("left its member", name))
        for other, (spot, r) in rings.items():
            near = QPointF(max(box.left(), min(spot.x(), box.right())), max(box.top(), min(spot.y(), box.bottom())))
            if math.dist(spot.toTuple(), near.toTuple()) < r + 2:
                met.append(("ring", name, other))
        if name == g.view.lead:
            continue
        for pair in g.pairs():
            if name not in pair and all(end in plan.spots for end in pair):
                path = g.panel_wire(*pair, plan.spots, plan)
                if any(box.contains(path.pointAtPercent(k / 200)) for k in range(201)):
                    met.append(("wire", name, pair))
    return met


@pytest.mark.parametrize("n", [3, 5, 8])
def test_the_orbit_gives_way_to_the_rows_where_a_members_words_would_not_stand_clear(qapp, monkeypatch, n):
    """Not a set width: measured. From the narrowest width where every member's name and state word stand
    clear in the Orbit, the Orbit; under it the Rows, as high as they ask, with each member's model and
    context once the panel is wide enough. The Orbit says neither (the lines below the picture do)."""
    g = teamgraph.TeamGraph(now=Clock(), panel=True)
    try:
        view = long_team(n)
        g.set(view, [], COLOURS)
        fits = {width: g.fits(width) for width in range(160, 1201, 10)}
        least = min(width for width, ok in fits.items() if ok)
        assert all(fits[width] for width in range(least, 1201, 10)), n  # wider never stops fitting
        high = g.orbit_height(least)
        assert standing_clear(g, g.plan(least, high, "orbit"), least, high - teamgraph.PANEL_FOOT) == [], n
        under = least - 10
        assert standing_clear(g, g.plan(under, g.orbit_height(under), "orbit"), under,
                              g.orbit_height(under) - teamgraph.PANEL_FOOT), n  # something meets there
        stacked = g.stacks(under)  # long names: stacked where a row beside the lead would cut one short
        assert g.heightForWidth(least) == high and g.heightForWidth(under) == g.rows_height(under)
        assert g.rows_height(under) == (teamgraph.ROWS_TOP + teamgraph.ROW * (n if stacked else max(n - 1, 3)) + 8
                                        + teamgraph.PANEL_FOOT)
        drawn = []
        draw = QPainter.drawText
        monkeypatch.setattr(QPainter, "drawText", lambda painter, *args: (
            drawn.extend(a for a in args if isinstance(a, str)), draw(painter, *args))[1])
        for width, kind, facts in ((least, "orbit", False), (under, "rows", under > teamgraph.ROWS_FACTS_FROM),
                                   (teamgraph.ROWS_FACTS_FROM, "rows", False)):
            if kind == "rows" and width >= least:
                continue
            g.resize(width, g.heightForWidth(width))
            g.show()
            drawn.clear()
            g.grab()
            plan = g.panel_now()
            others = {m.name for m in view.members} - {"lead"}
            if kind == "rows" and g.stacks(width):
                kind, others = "stack", others | {"lead"}
            assert plan.kind == kind and g.rows == (others if kind != "orbit" else set()), (n, width)
            said = " ".join(drawn)
            assert ("sonnet · 22%" in said) is facts, (n, width)  # the model and context of the second
            for one in view.members:
                assert one.name[:6] in said, (n, width, one.name)  # each named, if cut short
            if kind == "stack":  # the lead the first row, every ring in one column
                assert g.drawn["lead"].y() < min(g.drawn[name].y() for name in others - {"lead"})
                assert {g.drawn[name].x() for name in others} == {teamgraph.STACK_COL}
            if kind == "rows":
                lead = g.drawn["lead"]
                assert all(g.drawn[name].x() > lead.x() + 40 for name in others)  # the lead on the left
                rows = sorted(g.drawn[name].y() for name in others)
                assert all(b - a == teamgraph.ROW for a, b in pairwise(rows))  # a row each
        g.hide()
    finally:
        g.close()
        g.deleteLater()
    qapp.processEvents()


def test_in_the_orbit_the_words_stand_outside_and_an_arc_between_two_members_bows_in(qapp):
    g = teamgraph.TeamGraph(now=Clock(), panel=True)
    try:
        g.set(long_team(5), [], COLOURS)
        g.resize(700, g.heightForWidth(700))
        g.show()
        g.grab()
        centre, _, ry = g.ring
        lead = g.view.lead
        for name, box in g.boxes.items():
            spot, r = g.drawn[name], g.radius[name]
            if name != lead and centre.y() - spot.y() > 0.35 * ry:
                assert box.bottom() <= spot.y() - r, name  # standing high: its words over it
            else:
                assert box.top() >= spot.y() + r, name  # else under it
        a, b = "checkout-frontend", "payments-api"
        middle = g.wire(a, b, g.drawn).pointAtPercent(0.5)
        chord = (g.drawn[a] + g.drawn[b]) * 0.5
        assert math.dist(middle.toTuple(), centre.toTuple()) < math.dist(chord.toTuple(), centre.toTuple()) - 10
        assert g.wire("lead", a, g.drawn).pointAtPercent(0.5) == (g.drawn["lead"] + g.drawn[a]) * 0.5  # straight
    finally:
        g.close()
        g.deleteLater()
    qapp.processEvents()
    bend = teamgraph.inward(QPointF(-100, 0), QPointF(100, 0), QPointF(0, 0), 20)
    assert bend == QPointF(0, 60)  # a chord through the middle bows past the lead: half way, 30 off it
    assert teamgraph.inward(QPointF(-100, 100), QPointF(100, 100), QPointF(0, 0), 20) == QPointF(0, 45)


def test_words_on_the_wire_between_two_other_members_do_not_stand_clear(qapp):
    """The Orbit gives way to the Rows when a member's words would sit on a wire between two others (the
    lead's own wires start under its words: those may)."""
    spokes = [{"from": "lead", "to": name, "count": 1} for name in "abcd"]
    shown = {}
    for linked in (True, False):
        g = teamgraph.TeamGraph(now=Clock(), panel=True)
        g.set(team(member("lead"), *(member(name) for name in "abcd"),
                   wires=[*spokes, *([{"from": "a", "to": "b", "count": 1}] if linked else [])]), [], COLOURS)
        shown[linked] = g
    g = shown[True]
    high = g.orbit_height(600)
    plan = g.plan(600, high, "orbit")
    assert plan.clear
    middle = g.panel_wire("a", "b", plan.spots, plan).pointAtPercent(0.5)
    box = QRectF(middle.x() - 20, middle.y() - 8, 40, 16)  # c's words on the a-b wire, c over them
    moved = replace(plan, spots={**plan.spots, "c": QPointF(middle.x(), box.top() - teamgraph.GAP - plan.radius["c"])},
                    words={**plan.words, "c": (box, plan.words["c"][1])})
    band = high - teamgraph.PANEL_FOOT
    assert not g.stands_clear(moved, 600, band, "lead")
    assert shown[False].stands_clear(moved, 600, band, "lead")  # no wire there: clear
    assert g.stands_clear(moved, 600, band, "c")  # the lead's words may sit on wires: named the lead, c's may
    for made in shown.values():
        made.deleteLater()
    qapp.processEvents()


def test_a_message_takes_its_wires_time_and_its_receiver_swells_as_it_catches_it(graph):
    assert teamgraph.swell(0) == teamgraph.swell(1) == 0 and teamgraph.swell(0.3) > 0.5
    assert teamgraph.in_out(0.5) == 0.5 and teamgraph.in_out(0.1) < 0.1 and teamgraph.in_out(0.9) > 0.9
    for panel in (False, True):
        g = graph(panel=panel)
        g.set(resting_team(), [], COLOURS)
        g.grab()
        g.set(resting_team(), said(("lead", "api"), ("tests", "ui")), COLOURS)
        flight = g.flights[0]
        g.clock.at = flight.start + (flight.lands - flight.start) / 4
        assert g.lit(flight, g.clock.at) == pytest.approx(0.25 + 0.75 * teamgraph.in_out(0.25))  # its wire
        grown = {}

        def drawing(p, one, spot, grow, grown=grown, real=g.draw_member):
            grown[one.name] = grow
            return real(p, one, spot, grow)

        g.draw_member = drawing
        g.clock.at = flight.lands + teamgraph.CATCH_SECONDS * 0.3
        g.grab()
        assert grown["api"] == pytest.approx(1 + teamgraph.CATCH_SWELL * teamgraph.swell(0.3)) and grown["ui"] == 1
        g.clock.at = flight.lands + teamgraph.CATCH_SECONDS
        g.grab()
        assert grown["api"] == 1
        g.set_motion("calm")
        assert g.flights == [] and g.catch("api", flight.lands + teamgraph.CATCH_SECONDS * 0.3) == 0  # calm: nothing swells
        del g.draw_member


def test_the_newer_line_at_the_foot_rises_into_place_as_the_older_fades(graph, monkeypatch):
    lines = []
    draw = QPainter.drawText

    def drawing(painter, *args):
        if isinstance(args[0], QRectF) and isinstance(args[-1], str):
            lines.append((args[0].top(), args[-1]))
        return draw(painter, *args)

    monkeypatch.setattr(QPainter, "drawText", drawing)
    g = graph(panel=True)
    g.set(resting_team(), said(("lead", "api")), COLOURS)
    g.set(resting_team(), [*said(("lead", "api")), teams.Message(T0 + timedelta(minutes=1), "api", "ui", "Run it")],
          COLOURS)
    g.clock.at += teamgraph.CAPTION_FADE / 2
    lines.clear()
    g.grab()
    top = g.foot().top()
    tops = {words: at for at, words in lines}
    assert tops["Run it"] == pytest.approx(top + teamgraph.CAPTION_RISE / 2)  # half way in, half risen
    assert tops["message 0 from lead to api"] == pytest.approx(top)  # the older fades where it was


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


@pytest.mark.parametrize("where", ["panel", "wide", "narrow"])
def test_each_members_words_stay_in_the_picture_clear_of_the_rings_and_each_other(qapp, where):
    """The Preview's picture (at its own width), the Team panel and the narrow panel, one to seven members round the lead:
    every member's words are drawn, inside the picture over the line at the foot, on no ring and on no
    other member's words; fewer lines as the team grows (hovering says the rest)."""
    for n in range(1, 8):
        made = {"panel": lambda: teamgraph.TeamGraph(now=Clock(), panel=True),
                "wide": lambda: teamgraph.TeamGraph(now=Clock()),
                "narrow": lambda: teamgraph.TeamGraph(compact=True, now=Clock())}[where]()
        made.resize(*{"panel": (340, 260), "wide": (900, 560), "narrow": (220, 300)}[where])
        made.show()
        try:
            view = roster(n)
            made.set(view, said(("lead", "api")), COLOURS)
            if where == "panel":  # as high as its width asks
                made.resize(340, made.heightForWidth(340))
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
            assert made.lines_kept(n) == ({"panel": [2] * 7, "wide": [3] * 7, "narrow": [2] * 6 + [1]}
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


@pytest.mark.parametrize("panel", [False, True])
def test_only_the_faces_are_drawn_over_a_still_picture_of_the_rest(graph, panel, monkeypatch):
    """Full motion with nothing flying: while one member does something every face moves, one that is closed does not.
    What stands (the wires, the rings that do not turn, the words) is drawn once, in a still picture and one laid
    over the pulses; a breath draws only the faces. Both are drawn again only when something changes."""
    monkeypatch.setattr(facemarks, "of", lambda key: facemarks.PLAIN)  # no mark where the colour is looked at
    g = graph(panel=panel)
    busy = busy_team()
    shut = "ui"
    busy = replace(busy, members=[replace(m, state="closed", tone="closed") if m.name == shut else m for m in busy.members])
    g.set(busy, [], COLOURS)  # the lead at work, tests needs you
    moves = {m.name for m in busy.members} - {shut}
    members, glows = [], []
    real_member, real_aura = g.draw_member, g.draw_aura
    g.draw_member = lambda p, member, *rest: (members.append(member.name), real_member(p, member, *rest))
    g.draw_aura = lambda p, member, *rest: (glows.append(member.name), real_aura(p, member, *rest))
    g.grab()
    assert g.moving() == moves and sorted(members) == ["api", "lead", "tests", "ui"]  # each once: in the still picture or over it
    still, over = g.still.toImage(), g.over.toImage()

    def chin(m):
        spot = g.drawn[m.name]
        r = g.radius[m.name]  # beside its own mark
        return QRectF(spot.x() - 0.2 * r, spot.y() + 0.6 * r, 1, 1).toAlignedRect().topLeft()

    for m in busy.members:
        there = still.pixelColor(chin(m))
        assert (there == QColor(g.ground())) == (m.name in moves) and over.pixelColor(chin(m)).alpha() == 0, m.name
        assert m.name in moves or close(there, g.fill_of(m)), m.name
    for name in moves:  # their words are over the glows too, on their backing
        assert over.pixelColor(g.boxes[name].toAlignedRect().center()).alpha() > 0, name
    members.clear()
    glows.clear()
    g.clock.at += 0.4
    g.grab()
    assert members == [] and set(glows) == moves  # a breath: their pulses (and faces) alone
    shown = g.grab().toImage()
    for m in busy.members:
        got, want = shown.pixelColor(chin(m)), g.fill_of(m)  # its colour, or that in the shade of its foot, for it leans
        assert abs(got.hue() - want.hue()) < 6 and want.value() * 0.55 < got.value() < want.value() + 16, m.name
        assert not close(got, QColor(g.ground())), m.name
    asked = []
    g.update = lambda *rect: asked.append(rect[0])
    g.on_breath()
    del g.update, g.draw_member, g.draw_aura
    for name in ("lead", "tests"):  # as far as its pulse and pen reach, or a z over it, and no farther: its words stay
        spot, reach = g.drawn[name], g.radius[name] + 2 + 12 * g.aura_scale(name) + 1
        aura = QRectF(spot.x() - reach, spot.y() - reach, reach * 2, reach * 2).toAlignedRect()
        most = max(aura.width() + 8, 4 * g.radius[name])
        assert any(rect.contains(aura) and rect.width() <= most for rect in asked), name
    assert not any(rect.contains(g.drawn[shut].toPoint()) for rect in asked)
    monkeypatch.setattr(poses, "beats", lambda *_: 1)  # each time, one that waits or rests too
    for _ in range(4):  # what a breath asks, painted over the frame before it: the picture drawn whole, to the pixel
        frame = g.grab().toImage()
        g.clock.at += 0.3
        asked.clear()
        g.update = lambda *rect: asked.append(rect[0])
        g.on_breath()
        del g.update
        p = QPainter(frame)
        for rect in asked:
            g.render(p, rect.topLeft(), QRegion(rect))
        p.end()
        assert frame == g.grab().toImage()


def test_every_picture_breathes_on_one_clock(graph):
    """The pictures breathing in a window tick on one clock (Beat), so the window composes and flushes them once a
    beat, not once for each; one hidden or gone is off it, and with none it stops."""
    a, b = graph(panel=True), graph(panel=True)
    a.set(busy_team(), [], COLOURS)
    b.set(busy_team(), [], COLOURS)
    beat = teamgraph.beat()
    assert a.breaths.isActive() and b.breaths.isActive() and beat.timer.isActive()
    assert beat.graphs[-2:] == [a, b] and beat.timer.interval() == teamgraph.BREATH_MS
    ticked = []
    for g in (a, b):
        g.on_breath = lambda g=g: ticked.append(g)
    beat.tick()
    assert ticked == [a, b]  # in the same turn of the loop
    a.hide()
    assert a not in beat.graphs and b in beat.graphs and beat.timer.isActive()
    b.set(resting_team(), [], COLOURS)
    b.clock.at += teamgraph.CALMS + 0.1  # its faces come to a rest first
    del b.on_breath
    b.on_breath()
    assert b not in beat.graphs and not b.breaths.isActive()
    assert beat.graphs or not beat.timer.isActive()  # nobody breathing: the clock stops
    gone = teamgraph.TeamGraph(panel=True, now=Clock())
    gone.resize(600, 300)
    gone.show()
    gone.set(busy_team(), [], COLOURS)
    assert gone in beat.graphs
    gone.deleteLater()  # with its window, never hidden first
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    beat.tick()  # no error from a picture deleted: it is off the clock
    assert all(g is not gone for g in beat.graphs)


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
    corners = []  # each rounded box drawn: the corners look 2 allows at most
    rounded = QPainter.drawRoundedRect
    monkeypatch.setattr(QPainter, "drawRoundedRect",
                        lambda painter, *args: (corners.append(args[1]), rounded(painter, *args))[1])
    boxes = {}
    for over in (True, False):
        g = graph()
        g.words_over = over
        g.set(resting_team(), [], COLOURS)
        g.set(resting_team(), said(("lead", "api")), COLOURS)
        g.clock.at = (g.flights[0].leaves + g.flights[0].lands) / 2
        corners.clear()
        g.grab()
        boxes[over] = len(corners)
        g.clock.at = g.flights[0].lands + 0.1
        assert bool(g.bubbles(g.clock.at)) is over
        assert any("message 0 from lead to api" == s.words for s, _ in g.caption(g.clock.at))
        assert corners and max(corners) <= look.RADIUS  # look 2: no corner rounder than a card's
    assert boxes[True] == boxes[False] + 1  # a rider's box, on its way


@pytest.mark.parametrize("kind", ["full", "compact", "panel"])
def test_words_are_in_the_ui_family_and_only_model_and_context_in_the_monospace(graph, monkeypatch, kind):
    """Look 2's font rule in every picture: names, state words, 'you' and the foot line's message in the
    UI family; a member's model and context (a readout) in the monospace."""
    drawn: list[tuple[str, str]] = []
    draw = QPainter.drawText
    monkeypatch.setattr(QPainter, "drawText", lambda painter, *args: (
        drawn.extend((painter.font().family(), a) for a in args if isinstance(a, str)), draw(painter, *args))[1])
    g = graph(compact=kind == "compact", panel=kind == "panel")
    members = [replace(m, context=0.22) for m in resting_team().members]
    g.set(replace(resting_team(), members=members), said((teams.YOU, "lead"), ("lead", "api")), COLOURS)
    if kind == "panel":  # the Rows (as where the Orbit does not fit), wide enough for model and context
        monkeypatch.setattr(g, "fits", lambda width: False)
        g.resize(480, g.heightForWidth(480))
    g.clock.at += 5
    drawn.clear()
    g.grab()
    ui, mono = look.ui_family(), look.mono_family()
    assert ui != mono
    words = {text: family for family, text in drawn}
    assert words["api"] == ui and words["you"] == ui
    assert words["message 1 from lead to api"] == ui
    assert words[next(t for t in words if t.startswith("lead → api"))] == ui
    if kind != "compact":  # the narrow picture shows a name and a word, no readout
        assert words["idle"] == ui
        readouts = [family for text, family in words.items() if "22%" in text]
        assert readouts and set(readouts) == {mono}
    assert {family for family, _ in drawn} <= {ui, mono}
    assert all(family == mono for family, text in drawn if text.isdigit() or "%" in text)


def named(name: str, drawn: list[str], least: int = 4) -> bool:
    """Whether a member is named among the words drawn: whole, or cut short to its first letters (least of them
    at least) and '…'. How many letters fit is the font's: DejaVu Sans (Linux) is wider than Segoe UI."""
    for words in drawn:
        words = words.removeprefix("★ ")
        if words == name or (words.endswith("…") and len(words[:-1].rstrip()) >= least
                             and name.startswith(words[:-1].rstrip())):
            return True
    return False


def test_a_name_cut_short_still_names_its_member():
    assert named("payments-api", ["payments-api"]) and named("payments-api", ["★ payments-api"])
    assert named("payments-api", ["paymen…"]) and named("payments-api", ["payme…"])  # Segoe UI's, DejaVu Sans'
    assert not named("payments-api", ["pay…"]) and not named("payments-api", ["paymant…"])
    assert not named("payments-api", ["payments"])  # cut without its '…': not a name
    assert not named("lead", ["★ leader"]) and named("lead", ["★ lead"])


@pytest.mark.parametrize("n", [3, 4, 5, 8])
def test_in_the_teams_dock_no_words_meet_a_ring_a_wire_or_other_words(qapp, monkeypatch, n):
    """The Teams dock's widths (its least, 150 to 174 as it opens, 250, 335 widened): measured as the
    Preview's, the Orbit where it stands clear, else the Rows, stacked where a row beside the lead would
    cut a name short. Every member's words clear of the rings (and of their pulse and ripples), the wires,
    the edges and each other; each named (whole from 250), its state word said, your corner and the line at
    the foot kept."""
    clock = Clock()
    g = teamgraph.TeamGraph(now=clock, panel=True)
    rings: list[tuple[QPointF, float]] = []
    ellipse = QPainter.drawEllipse
    monkeypatch.setattr(QPainter, "drawEllipse", lambda painter, *args: (
        rings.append((QPointF(args[0]), float(args[1]))) if len(args) == 3 else None, ellipse(painter, *args))[1])
    drawn: list[str] = []
    text = QPainter.drawText
    monkeypatch.setattr(QPainter, "drawText", lambda painter, *args: (
        drawn.extend(a for a in args if isinstance(a, str)), text(painter, *args))[1])
    try:
        view = long_team(n)
        history = said((teams.YOU, "lead"))
        g.set(view, history, COLOURS)
        g.show()
        for width in (teamgraph.PANEL_LEAST, 150, 174, 250, 335):
            high = g.heightForWidth(width)
            g.resize(width, high)
            plan = g.panel_now()
            assert standing_clear(g, plan, width, high - teamgraph.PANEL_FOOT) == [], (n, width)
            boxes = {name: box for name, (box, _) in plan.words.items()}
            for pair in g.pairs():  # the wires drawn (from your corner only a message flies, a moment)
                path = g.panel_wire(*pair, plan.spots, plan)
                points = [path.pointAtPercent(k / 200) for k in range(201)]
                assert all(0 <= point.x() <= width for point in points), (n, width, pair)
                others = [box for name, box in boxes.items() if name not in pair]  # (the lead's on a backing)
                assert not any(box.contains(point) for point in points for box in others), (n, width, pair)
                if plan.kind == "stack":  # round the rings between its ends, on their left
                    between = [(plan.spots[name], plan.radius[name]) for name in plan.spots
                               if name not in pair and name != teams.YOU]
                    assert all(math.dist(point.toTuple(), spot.toTuple()) > r for point in points
                               for spot, r in between), (n, width, pair)
                    assert all(point.x() <= teamgraph.STACK_COL + 0.5 for point in points), (n, width, pair)
            if plan.kind == "orbit":
                continue
            assert plan.kind == ("stack" if g.stacks(width) else "rows")
            drawn.clear()
            rings.clear()  # every ring drawn round each member at this width, its pulse's and ripples' too
            base = math.ceil(clock.at / teamgraph.NEEDS_PERIOD) + 100
            for k in range(13):  # the pulse of the one that needs you at each phase, then a message landing
                if k < 12:
                    clock.at = teamgraph.NEEDS_PERIOD * (base + k / 12)  # the pulse's phases, its widest too
                else:
                    history.append(teams.Message(T0 + timedelta(minutes=width), "lead", "checkout-frontend", f"go {width}"))
                    g.set(view, history, COLOURS)
                    clock.at = g.flights[-1].lands + 0.05
                g.grab()
            assert len({box.left() for box in boxes.values()}) == 1 or plan.kind == "rows"  # stacked: in line
            for name, box in boxes.items():
                spot = plan.spots[name]
                if name in plan.rows:  # a row's words: ROW_GAP past its ring
                    assert box.left() >= spot.x() + plan.radius[name] + teamgraph.ROW_GAP, (n, width, name)
                reach = max((r for centre, r in rings if centre == spot), default=plan.radius[name])
                assert spot.x() + reach + 1 <= box.left(), (n, width, name, reach)  # a pixel clear at least
            said_now = " ".join(drawn)
            assert "★ lead" in drawn, (n, width)
            for one in view.members:
                assert named(one.name, drawn, len(one.name) if width >= 250 else 4), (n, width, one.name)  # whole from 250
                assert teamwords.member_status_words(one)[:4] in said_now, (n, width, one.name)
            last = g.caption(clock.at)[-1][0]  # the line at the foot: who to whom, if cut short
            assert "you" in drawn and named(f"{last.sender} → {last.receiver}", [t.rstrip() for t in drawn], 2), (n, width)
    finally:
        g.close()
        g.deleteLater()
    qapp.processEvents()


def test_the_rows_stand_beside_the_lead_while_every_name_fits_there_else_they_stack(qapp, monkeypatch):
    """Measured on the names: short ones keep the Rows beside the lead (it on the left, half way down);
    at the same width long ones would be cut short there, so the Rows stack (the lead the first row). The
    pulse of one that needs you stays short of its row's words."""
    clock = Clock()
    g = teamgraph.TeamGraph(now=clock, panel=True)
    monkeypatch.setattr(g, "fits", lambda width: False)  # the Rows, as where the Orbit does not fit
    rings: list[tuple[QPointF, float]] = []
    ellipse = QPainter.drawEllipse
    monkeypatch.setattr(QPainter, "drawEllipse", lambda painter, *args: (
        rings.append((QPointF(args[0]), float(args[1]))) if len(args) == 3 else None, ellipse(painter, *args))[1])
    try:
        short = team(*(member(name) for name in ("lead", "api", "ui", "db", "ops", "qa", "docs")),
                     member("tests", "needs-you", "needs you", "your-turn!", needs_you=True))
        for view, kind in ((short, "rows"), (long_team(8), "stack")):
            g.set(view, [], COLOURS)
            g.resize(300, g.heightForWidth(300))
            plan = g.panel_now()
            assert plan.kind == kind and g.stacks(300) is (kind == "stack")
            others = [m.name for m in view.members if m.name != "lead"]
            ys = sorted(plan.spots[name].y() for name in others)
            g.show()
            base = math.ceil(clock.at / teamgraph.NEEDS_PERIOD) + 100  # past the members' move to their rows
            for k in range(12):
                clock.at = teamgraph.NEEDS_PERIOD * (base + k / 12)
                g.grab()
            for name in others:
                spot, box = plan.spots[name], plan.words[name][0]
                assert spot.x() + max((r for centre, r in rings if centre == spot), default=plan.radius[name]) + 1 <= box.left(), (kind, name)
            rings.clear()
            if kind == "rows":
                assert plan.spots["lead"].x() + 40 < min(plan.spots[name].x() for name in others)
                assert ys[0] < plan.spots["lead"].y() < ys[-1]
                assert g.heightForWidth(300) == teamgraph.ROWS_TOP + teamgraph.ROW * 7 + 8 + teamgraph.PANEL_FOOT
            else:
                assert plan.spots["lead"].y() < ys[0] and plan.spots["lead"].x() == plan.spots[others[0]].x()
                assert g.heightForWidth(300) == teamgraph.ROWS_TOP + teamgraph.ROW * 8 + 8 + teamgraph.PANEL_FOOT
    finally:
        g.close()
        g.deleteLater()
    qapp.processEvents()
