"""The Teams panel's graph space (desktop/graphspace.py), offscreen with a clock of the test's own: the layout
settling still, what wakes it, hover, clicks, the wheel, messages flying, the motion modes, the words and the
narrow fallback. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import math
import os
from datetime import datetime, timedelta
from itertools import combinations
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import faces, look, rail, teamgraph
from tabmancer.desktop import graphspace as G
from tabmancer.sessions import Exit, Session

look.fonts_for_offscreen()
T0 = datetime(2026, 1, 5, 10, 0)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def full_motion(monkeypatch):
    monkeypatch.setattr(G, "motion", lambda: "full")  # whatever the machine's config says


@pytest.fixture(autouse=True)
def closed(qapp):
    """Each test's spaces closed after it: none left on the screen for the next test file's windows."""
    yield
    for left in QApplication.topLevelWidgets():
        if isinstance(left, (G.GraphSpace, G.TeamsSpace)):
            left.close()
            left.deleteLater()
    qapp.processEvents()


class Clock:
    def __init__(self) -> None:
        self.at = 100.0

    def __call__(self) -> float:
        return self.at


def members(team="shop", names=("lead", "api", "ui", "tests"), states=None, cli=None) -> list[G.Member]:
    states, cli = states or {}, cli or {}
    return [G.Member(team, name, name == "lead", states.get(name, "idle"), cli.get(name, "claude"),
                     f"{name} model", session=f"{team}-{name}-id") for name in names]


def made(qapp, shown=None, links=None, size=(640, 420), clock=None):
    clock = clock or Clock()
    space = G.GraphSpace(now=clock)
    space.resize(*size)
    space.show()
    qapp.processEvents()
    if shown is not None:
        space.set_members(shown, links)
    return space, clock


def run(space, clock, most=2000):
    """Frames at 60 a second until nothing moves (as the frame timer would)."""
    for _ in range(most):
        if not space.frames.isActive():
            return
        clock.at += 0.016
        space.on_frame()
    raise AssertionError("still moving")


def screen(space, key):
    n = space.space.nodes[key]
    return space.to_screen(n.x, n.y)


def hover(space, point):
    """The pointer over a point (no button): QTest's mouseMove sends nothing on the offscreen platform."""
    point = QPointF(point)
    space.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, point, space.mapToGlobal(point), Qt.MouseButton.NoButton,
                                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


def boxes(space):
    return [n for n in space.space.alive()]


def test_the_first_show_lays_the_teams_out_at_once_and_still(qapp):
    space, clock = made(qapp, members() + members("docs", ("lead", "guides", "site")))
    assert not space.space.running() and all(n.born == -math.inf for n in space.space.nodes.values())
    run(space, clock)  # only the view coming to its fit
    assert not space.frames.isActive() and not space.breaths.isActive()
    assert set(space.teams()) == {"shop", "docs"} and G.YOU in space.space.nodes
    for n in space.space.alive():  # every dot in the view, over the foot
        spot = screen(space, n.key)
        assert 0 <= spot.x() <= space.width() and 0 <= spot.y() <= space.height() - G.FOOT, n.key
    leads = {k for k, link in space.space.links.items() if link.kind == "lead"}
    assert G.pair("shop/lead", "shop/api") in leads and G.pair("docs/lead", "docs/site") in leads
    assert not any("shop/" in a and "docs/" in b or "docs/" in a and "shop/" in b for a, b in space.space.links)


def test_no_two_dots_words_sit_on_each_other(qapp):
    space, _clock = made(qapp, members() + members("search", ("lead", "index", "ranker", "crawler", "ui")))
    for a, b in combinations(boxes(space), 2):
        over_x = a.half + b.half - abs(a.x - b.x)
        top_a, top_b = a.y - a.radius, b.y - b.radius
        over_y = (a.below + b.below) / 2 - abs(top_b + b.below / 2 - top_a - a.below / 2)
        assert over_x <= 2 or over_y <= 2, (a.key, b.key, over_x, over_y)


def test_a_box_is_as_wide_as_its_words(qapp):
    node = G.Node("shop/x", "shop", "a-rather-long-name", False, 0, 0, 0, model="opus 5.5 · xhigh")
    node.measure()
    short = G.Node("shop/y", "shop", "ui", False, 0, 0, 0)
    short.measure()
    assert node.half > short.half >= short.radius + 2 and node.below > short.below  # a model line: lower too


def test_at_rest_the_working_and_needs_you_dots_move_each_beat_the_others_now_and_then_and_only_round_themselves(qapp):
    space, clock = made(qapp, members(states={"api": "working", "tests": "needs"}))
    run(space, clock)
    assert not space.frames.isActive() and space.breaths.isActive()
    assert space in teamgraph.beat().graphs
    asked, busy = [], {space.face_rect(n, clock.at) for n in space.space.alive() if n.key != "you" and n.state != "idle"}
    space.update = lambda *rect: asked.append(rect)
    counts = []
    for _ in range(12):
        clock.at += 0.066
        before = len(asked)
        space.on_breath()
        counts.append(len(asked) - before)
        assert busy <= {rect for (rect,) in asked[before:]}
    assert len(busy) == 2 and min(counts) == 2 and sum(counts) <= 12 * 3.4  # one that rests only breathes
    assert all(len(r) == 1 for r in asked)
    for (rect,) in asked:  # its aura's square, a small share of the space
        assert rect.width() < space.width() / 5 and rect.height() < space.height() / 3
    space.update = lambda *rect: None
    space.set_members(members())  # all quiet again: a moment later off the Beat
    for _ in range(50):
        clock.at += 0.05
        space.on_breath()
        space.on_frame()
    assert not space.breaths.isActive() and space not in teamgraph.beat().graphs


def test_a_poll_with_nothing_new_wakes_nothing(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    cache = space.cache
    space.set_members(members())
    assert not space.frames.isActive() and space.cache is cache


def test_a_state_change_draws_again_without_moving_the_space(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    where = {k: (n.x, n.y) for k, n in space.space.nodes.items()}
    space.set_members(members(states={"ui": "stopped"}))
    assert space.cache is None and not space.space.running()
    assert space.space.nodes["shop/ui"].state == "stopped"
    assert {k: (n.x, n.y) for k, n in space.space.nodes.items()} == where


def test_a_member_grows_in_and_another_shrinks_away(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    space.set_members(members(names=("lead", "api", "ui", "docs")))
    new, old = space.space.nodes["shop/docs"], space.space.nodes["shop/tests"]
    assert new.born == clock.at and old.gone == clock.at and space.frames.isActive()
    assert space.grow(new, clock.at) == 0 and space.grow(old, clock.at) == 1
    clock.at += G.APPEAR / 2
    assert 0 < space.grow(new, clock.at) < 1 and 0 < space.grow(old, clock.at) < 1
    run(space, clock)
    assert "shop/tests" not in space.space.nodes and not any("shop/tests" in k for k in space.space.links)
    assert G.pair("shop/lead", "shop/docs") in space.space.links


def test_one_small_team_in_a_wide_panel_is_never_blown_up(qapp):
    space, clock = made(qapp, members(names=("lead", "api")), size=(1200, 700))
    run(space, clock)
    assert space.cam.s == pytest.approx(G.FIT_MOST)  # its words at their own size: the wheel can go nearer


def test_a_new_team_fits_the_view_again_and_the_last_member_takes_you_with_it(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    space.zoom_by(4.0)  # a view of your own
    space.snap_still()
    space.set_members(members(names=("lead", "api", "ui", "tests", "new")))
    assert not space.fitting
    space.set_members(members() + members("docs", ("lead", "site")))
    assert space.fitting and "docs" in space.teams()  # it would stand out of sight
    run(space, clock)
    space.set_members([])
    run(space, clock)
    assert space.space.nodes == {} and space.space.links == {}
    assert not space.frames.isActive() and not space.breaths.isActive()


def test_a_team_nobody_leads_holds_together_by_links_never_drawn(qapp):
    peers = [G.Member("pair", name, False) for name in ("a", "b", "c")]
    space, _clock = made(qapp, peers)
    kinds = {link.kind for link in space.space.links.values()}
    assert kinds == {"kin"} and len(space.space.links) == 3
    assert space.neighbours("pair/a") == {"pair/a"}  # a kin link lights nothing
    a, b = space.space.nodes["pair/a"], space.space.nodes["pair/b"]
    assert math.hypot(a.x - b.x, a.y - b.y) < 200


def test_hover_lights_a_dot_and_its_neighbours_and_fades_the_rest(qapp):
    space, clock = made(qapp, members() + members("docs", ("lead", "site")))
    run(space, clock)
    hover(space, screen(space, "shop/lead"))
    assert space.hovered == "shop/lead"
    assert space.shade_aim(space.space.nodes["shop/api"]) == 1.0
    assert space.shade_aim(space.space.nodes["docs/site"]) == G.FADED
    assert space.frames.isActive()  # the fade, eased
    run(space, clock)
    assert space.space.nodes["docs/site"].shade == G.FADED
    space.leaveEvent(None)
    run(space, clock)
    assert space.hovered is None and space.space.nodes["docs/site"].shade == 1.0


def test_a_click_on_a_dot_picks_its_session_and_one_on_a_team_name_the_team(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    picked, teams_picked = [], []
    space.picked.connect(lambda team, session: picked.append((team, session)))
    space.team_picked.connect(teams_picked.append)
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=screen(space, "shop/api").toPoint())
    assert picked == [("shop", "shop-api-id")] and space.chosen == "shop/api"
    run(space, clock)
    space.grab()  # draws the still picture: the team names' places
    label = space.labels["shop"]
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=label.center().toPoint())
    assert teams_picked == ["shop"] and picked == [("shop", "shop-api-id")]
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=screen(space, G.YOU).toPoint())
    assert len(picked) == 1  # you: nothing to pick



def test_a_teams_name_leaves_the_minimaps_corner_and_the_others_stay(qapp):
    space, _ = two_teams(qapp)
    space.grab()
    before = {team: QRectF(box) for team, box in space.labels.items()}
    corner = before["shop"].adjusted(-8, -8, 8, 8)
    others = [team for team, box in before.items() if team != "shop" and not box.intersects(corner)]
    space.set_corner(corner)
    space.grab()
    assert not space.labels["shop"].intersects(corner)
    assert others and all(space.labels[team] == before[team] for team in others)
    there = QRectF(space.labels["shop"])
    space.set_corner(QRectF())  # the minimap gone: no name hops back
    space.grab()
    assert space.labels["shop"] == there


def test_a_teams_name_stays_out_from_under_the_panels_beside_the_sky(qapp):
    told = members("atlas", ("lead", "ios"), {"lead": "working", "ios": "needs"}) + members("billing", ("lead", "audit"))
    space, clock = made(qapp, told, size=(1280, 800))
    space.set_canvas_mode(True)
    space.set_hud_margins(260.0, 320.0)
    run(space, clock)
    sky, own = space.open_sky(), [n for n in space.space.alive() if n.team == "atlas"]
    for edge, inside in ((sky.left(), 34.0), (sky.right(), -34.0)):  # its middle right beside the panel
        space.pan_to_world(sum(n.x for n in own) / len(own) - (edge + inside - space.width() / 2) / space.cam.s, space.aim.y)
        space.snap_still()
        space.name_at.clear()
        space.grab()
        box = space.labels["atlas"]
        assert box.left() >= sky.left() - 8 and box.right() <= sky.right() + 8, (box, sky)


def test_so_far_out_that_there_are_no_words_the_heads_alone_fill_the_sky(qapp):
    many = [one for k in range(6) for one in members(f"team{k}", ("lead", "a-long-name-here", "another-long-name", "tests"))]
    space, clock = made(qapp, many, size=(360, 330))
    space.set_canvas_mode(True)
    space.set_hud_margins(0.0, 0.0)
    run(space, clock)
    nodes, s = space.space.alive(), space.aim.s
    assert G.words_fade(s) == 0.0  # else this is no test of it
    left, top, right, bottom = G.boxes_round(nodes, s)
    assert min(n.x for n in nodes) - G.FIT_PAD - 40 < left < right < max(n.x for n in nodes) + G.FIT_PAD + 40  # no words in it
    room = space.width() / (right - left), (space.view_height() - G.TEAM_ABOVE - 6) / (bottom - top)
    assert s <= min(room) + 0.001 and (s == pytest.approx(G.NO_NAMES) or s == pytest.approx(min(room), rel=0.02))
    assert G.boxes_round(nodes, G.NO_NAMES + 0.01)[2] > right + 20  # where they have words, those count


def two_teams(qapp, size=(640, 420)):
    """shop (four) and docs (two) with a lone session tied to you, settled."""
    lone = G.Member("", "Fix it", state="idle", session="lone-id")
    shown = members() + members("docs", ("lead", "site")) + [lone]
    space, clock = made(qapp, shown, {G.pair("/lone-id", G.YOU): ("you", 0)}, size=size)
    run(space, clock)
    return space, clock


def test_focus_eases_onto_a_team_nearer_dims_the_rest_and_fit_lets_it_go(qapp):
    space, clock = two_teams(qapp)
    whole = space.cam.s
    assert space.focused is None and space.focus_on() is None
    assert space.footer_words() == "click a team: focus it · double click fits"
    space.focus("docs")
    assert space.focused == space.focus_on() == "docs" and space.fitting and space.frames.isActive()
    run(space, clock)
    nodes = space.space.nodes
    assert space.cam.s > whole and space.cam.s <= G.FOCUS_MOST  # nearer, never past FOCUS_MOST
    docs = [n for n in nodes.values() if n.team == "docs"]
    middle = (min(n.x - n.half for n in docs) + max(n.x + n.half for n in docs)) / 2
    assert space.cam.x == pytest.approx(middle, abs=1)  # its own boxes in the middle of the view
    assert {n.key: n.shade for n in nodes.values()} == {
        **{n.key: 1.0 for n in docs}, **{n.key: G.DIMMED for n in nodes.values() if n.team != "docs"}}
    assert space.footer_words() == "docs · Esc: all teams · or a click on the ground"
    assert space.rank(nodes["shop/lead"], set()) == G.RANKS["lead"] + 10  # its words give way to the team in focus
    assert space.rank(nodes["docs/lead"], set()) == G.RANKS["lead"]
    space.grab()
    kept = space.cache
    space.focus("docs")  # again: nothing new, the still picture kept
    assert kept is not None and space.cache is kept and not space.frames.isActive()
    space.fit()
    run(space, clock)
    assert space.focused is None and all(n.shade == 1.0 for n in nodes.values())
    assert space.cam.s == pytest.approx(whole, abs=0.01)


def test_you_stay_lit_with_a_focused_team_tied_to_you_and_a_team_not_there_dims_nothing(qapp):
    space, clock = two_teams(qapp)
    you = space.space.nodes[G.YOU]
    space.focus("shop")
    assert space.shade_aim(you) == G.DIMMED  # nobody of shop waits for you
    space.set_members(members(states={"api": "needs"}) + members("docs", ("lead", "site")),
                      {G.pair("shop/api", G.YOU): ("you", 0)})
    run(space, clock)
    assert space.shade_aim(you) == 1.0  # api waits for you: you are part of the picture
    space.focus("docs")
    assert space.shade_aim(you) == G.DIMMED  # tied to another team than the one in focus
    space.focus("shop")
    space.focus("gone-team")
    assert space.focus_on() is None and space.shade_aim(space.space.nodes["docs/site"]) == 1.0
    space.focus(None)
    space.hovered = "docs/site"  # hover lights any dot, focus or not
    space.focus("shop")
    assert space.shade_aim(space.space.nodes["docs/site"]) == 1.0


def test_a_click_on_a_lead_or_a_name_focuses_its_team_a_member_is_picked_and_the_ground_lets_go(qapp):
    space, clock = two_teams(qapp)
    picked, teams_picked = [], []
    space.picked.connect(lambda team, session: picked.append((team, session)))
    space.team_picked.connect(teams_picked.append)
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=screen(space, "docs/lead").toPoint())
    assert space.focused == "docs" and teams_picked == ["docs"] and picked == [] and space.chosen is None
    run(space, clock)
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=screen(space, "docs/lead").toPoint())
    assert picked == [("docs", "docs-lead-id")] and space.chosen == "docs/lead"  # in focus: picked as any
    space.clicked(space.space.nodes["shop/api"])  # another team's member: picked, its team in focus
    assert picked[-1] == ("shop", "shop-api-id") and space.focused == "shop" and teams_picked == ["docs"]
    space.clicked(space.space.nodes["/lone-id"])  # a lone session: the focus let go
    assert picked[-1] == ("", "lone-id") and space.focused is None
    run(space, clock)
    space.grab()
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.labels["shop"].center().toPoint())
    assert space.focused == "shop" and teams_picked == ["docs", "shop"]
    run(space, clock)
    ground = QPoint(4, 4)
    assert space.node_at(QPointF(ground)) is None and space.team_at(QPointF(ground)) is None
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=ground)
    assert space.focused is None and teams_picked == ["docs", "shop"]


def test_a_right_click_on_a_dot_with_a_session_asks_for_its_menu(qapp):
    from PySide6.QtGui import QContextMenuEvent

    space, _ = two_teams(qapp)
    asked = []
    space.menu_asked.connect(lambda team, session, at: asked.append((team, session, at)))
    for key in ("shop/ui", G.YOU):
        at = screen(space, key).toPoint()
        space.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, at, space.mapToGlobal(at)))
    (said,) = asked  # you: no menu
    assert said == ("shop", "shop-ui-id", space.mapToGlobal(screen(space, "shop/ui").toPoint()))
    assert space.chosen == "shop/ui"


def test_a_drag_moves_the_dot_and_the_space_follows_without_the_view(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    start = screen(space, "shop/api").toPoint()
    QTest.mousePress(space, Qt.MouseButton.LeftButton, pos=start)
    assert space.dragging == "shop/api" and space.space.target == 0  # a click till it moves
    space.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(start + QPoint(60, 30)), QPointF(),
                                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    for _ in range(10):
        clock.at += 0.016
        space.on_frame()
    spot = screen(space, "shop/api")
    assert abs(spot.x() - start.x() - 60) < 1.5 and abs(spot.y() - start.y() - 30) < 1.5
    QTest.mouseRelease(space, Qt.MouseButton.LeftButton, pos=start + QPoint(60, 30))
    assert space.dragging is None and space.space.target == 0 and space.chosen is None  # a drag is no click
    run(space, clock)
    assert not space.space.running()


def test_the_wheel_zooms_round_the_pointer_and_dragging_the_ground_pans(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    s = space.cam.s
    point = QPointF(100, 100)
    under = space.to_world(point)
    space.wheelEvent(QWheelEvent(point, space.mapToGlobal(point), QPoint(), QPoint(0, 240), Qt.MouseButton.NoButton,
                                 Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert not space.fitting and space.aim.s == pytest.approx(min(4.0, s * 1.0015 ** 240))
    run(space, clock)
    assert space.to_world(point) == pytest.approx(under, abs=0.05)  # the world under the pointer stays
    ground = QPoint(5, 5)
    QTest.mousePress(space, Qt.MouseButton.LeftButton, pos=ground)
    space.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(ground + QPoint(40, 0)), QPointF(),
                                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert space.cam.x == pytest.approx(space.aim.x) and space.to_world(QPointF(45, 5))[0] == pytest.approx(
        space.to_world(QPointF(5, 5))[0] + 40 / space.cam.s)
    QTest.mouseRelease(space, Qt.MouseButton.LeftButton, pos=ground + QPoint(40, 0))
    QTest.mouseDClick(space, Qt.MouseButton.LeftButton, pos=ground)
    assert space.fitting


def test_a_message_goes_along_its_link_and_is_gone(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    space.send("shop/api", "shop/ui")  # no wire yet: one is made
    link = space.space.links[G.pair("shop/api", "shop/ui")]
    assert link.kind == "bus" and link.count == 0 and space.flows.going and space.frames.isActive()
    run(space, clock)
    assert space.flows.going == [] and space.ripples == [] and link.lit_at == -math.inf  # nothing glows after it
    space.send("shop/lead", G.YOU)
    assert space.space.links[G.pair("shop/lead", G.YOU)].kind == "you"
    space.send("shop/gone", "shop/ui")  # nobody: nothing
    assert [(g.a, g.b) for g in space.flows.going] == [("shop/lead", G.YOU)]


def test_while_only_messages_fly_the_still_picture_is_kept_and_only_their_ground_drawn(qapp):
    space, clock = made(qapp, members(states={"api": "working"}))
    run(space, clock)
    space.grab()
    space.send("shop/lead", "shop/tests")
    for _ in range(40):  # its breath, and out of its head
        clock.at += 0.016
        space.on_frame()
    space.full = space.reshaping(clock.at)
    assert not space.full and space.breaths.isActive()  # the arc keeps its Beat while a message flies
    asked = []
    space.update = lambda *rect: asked.append(rect)
    space.on_frame()
    assert asked and all(len(r) == 1 and r[0].width() < space.width() for r in asked)


def test_calm_motion_settles_at_once_shows_a_still_message_and_breathes_not(qapp, monkeypatch):
    space, clock = made(qapp, members(states={"api": "working", "ui": "needs"}))
    run(space, clock)
    space.set_motion("calm")
    assert not space.breaths.isActive() and not space.frames.isActive()
    space.set_members(members(names=("lead", "api", "ui", "tests", "docs"), states={"api": "working", "ui": "needs"}))
    assert space.space.nodes["shop/docs"].born == -math.inf and not space.space.running()
    assert not space.frames.isActive()
    space.send("shop/api", "shop/ui")
    (going,) = space.flows.going
    assert going.flow.still and space.unlit.isActive() and not space.frames.isActive()
    space.set_members(members(names=("lead", "api"), states={"api": "working"}))
    assert "shop/ui" not in space.space.nodes  # gone at once
    space.set_motion("off")
    space.send("shop/lead", "shop/api")
    assert space.flows.going == []
    assert not space.grab().isNull()


def test_a_deleted_space_leaves_the_beat(qapp):
    space, clock = made(qapp, members(states={"api": "working"}))
    run(space, clock)
    assert space in teamgraph.beat().graphs
    space.deleteLater()
    QApplication.sendPostedEvents(None, 0)
    teamgraph.beat().tick()
    assert all(teamgraph.isValid(g) for g in teamgraph.beat().graphs)


def test_hidden_it_runs_nothing(qapp):
    space, _clock = made(qapp, members(states={"api": "working"}))
    space.hide()
    assert not space.frames.isActive() and not space.breaths.isActive()
    space.set_members(members(names=("lead", "api", "x"), states={"api": "working"}))
    assert not space.frames.isActive() and not space.breaths.isActive()


def test_each_cli_has_its_shape(qapp):
    def painted(cli):
        image = QImage(40, 40, QImage.Format.Format_ARGB32)
        image.fill(QColor("black"))
        p = QPainter(image)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white"))
        G.draw_shape(p, cli, QPointF(20, 20), 10)
        p.end()
        return {(x, y) for x in range(40) for y in range(40) if image.pixelColor(x, y).red() > 128}

    circle, square, hexagon = painted("claude"), painted("agy"), painted("codex")
    assert len({frozenset(circle), frozenset(square), frozenset(hexagon)}) == 3
    assert (12, 12) in square and (12, 12) not in circle  # a square's corner is filled, a circle's not
    assert (20, 9) in hexagon and (9, 20) not in hexagon  # a point at the top, a flat side at the left
    for shape in (circle, square, hexagon):
        assert 0.75 < len(shape) / len(circle) < 1.3  # as large to the eye


def test_words_have_the_grounds_halo_and_are_made_once(qapp):
    runs = (("api", 11, False, False, look.TEXT),)
    one, again = G.sprite(runs, 1.0), G.sprite(runs, 1.0)
    assert one is again
    image = QImage(one.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor("#ff00ff"))
    p = QPainter(image)
    p.drawPixmap(0, 0, one)
    p.end()
    colours = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
    assert look.GROUND in colours and "#ff00ff" in colours  # a halo round the words, nothing boxed
    assert any(QColor(c).lightness() > 180 for c in colours)  # and the words in their colour


def test_a_teams_name_says_how_it_stands_in_a_few_words(qapp):
    space, _clock = made(qapp, members())
    nodes = lambda: [n for n in space.space.alive() if n.team == "shop"]
    space.cam.s = 1.0
    assert [r[0] for r in space.team_runs("shop", nodes())] == ["shop"]  # calm: its name
    space.set_members(members(states={"lead": "needs", "api": "working", "ui": "working", "tests": "stopped"}))
    words = space.team_runs("shop", nodes())
    assert words[1][0] == " · 1 needs you · 2 working"  # two at most
    space.cam.s = 0.3
    far = space.team_runs("shop", nodes())
    assert far[1][0] == " 1 !" and far[1][4] == look.RED and far[0][1] == G.TEAM_PX


def zoomed(space, zoom):
    """The view held at this zoom (no fit)."""
    space.fitting = False
    space.cam.s = space.aim.s = zoom
    space.cache = None


def test_far_out_only_the_hovered_and_its_neighbours_have_words(qapp):
    space, clock = made(qapp, members() + members("docs", ("lead", "site")), size=(400, 300))
    run(space, clock)
    zoomed(space, G.NAMES_FROM - G.NAMES_FADE - 0.05)
    drawn = []
    real = space.put

    def put(p, runs, at, opacity, centre=True):
        drawn.append((runs[0][0], opacity))
        return real(p, runs, at, opacity, centre)

    space.put = put
    space.grab()
    assert {w for w, o in drawn if o > 0.02} == {"shop", "docs"}  # the team names alone
    hover(space, screen(space, "shop/api"))
    run(space, clock)
    drawn.clear()
    space.grab()
    shown = {w for w, o in drawn if o > 0.02}
    assert {"api", "lead", "api model"} <= shown and "ui model" not in shown and "site" not in shown
    assert G.words_fade(G.NAMES_FROM) == 1.0 and G.words_fade(G.NAMES_FROM - G.NAMES_FADE) == 0.0
    assert 0 < G.words_fade(G.NAMES_FROM - G.NAMES_FADE / 2) < 1


def test_words_keep_their_own_size_at_any_zoom_and_never_sit_on_each_other(qapp):
    space, clock = made(qapp, members() + members("search", ("lead", "index", "ranker", "crawler", "ui")),
                        size=(500, 340))
    run(space, clock)
    sizes = {}
    for zoom in (1.0, 0.7, G.NAMES_FROM):
        zoomed(space, zoom)
        space.grab()
        spots = space.word_spots(clock(), list(space.space.nodes.values()), set())
        for n, runs, spot, seen in spots:
            assert runs[0][1] == (G.WORDS["model"] if runs[0][3] else
                                  G.WORDS[G.YOU if n.key == G.YOU else "lead" if n.lead else "member"])
            sizes.setdefault(runs[0][0], set()).add(round(spot.height(), 1))
        inner = [(n.key, spot.adjusted(G.HALO, G.HALO, -G.HALO, -G.HALO)) for n, _, spot, _ in spots]
        assert not any(a.intersects(b) for (one, a), (other, b) in combinations(inner, 2) if one != other), zoom
        assert not any(a.intersects(b) for _, a in inner for b in space.labels.values()), zoom  # nor a team's name
    assert all(len(tall) == 1 for tall in sizes.values())  # the same size near or far


def test_where_two_dots_words_would_meet_the_lower_one_goes(qapp):
    shown = [G.Member("shop", "lead", True, "idle", model="opus"), G.Member("shop", "api", False, "idle", model="m1"),
             G.Member("shop", "ui", False, "needs", model="m2")]
    space, clock = made(qapp, shown)
    run(space, clock)
    zoomed(space, 1.0)
    space.grab()
    nodes = space.space.nodes
    nodes["shop/api"].x, nodes["shop/api"].y = nodes["shop/ui"].x + 3, nodes["shop/ui"].y  # on top of each other
    words = lambda lit: {runs[0][0] for _, runs, _, _ in space.word_spots(clock(), list(nodes.values()), lit)}
    said = words(set())
    assert {"ui", "m2"} <= said and "api" not in said and "m1" not in said  # needs you beats the rest
    space.hovered = "shop/api"
    said = words({"shop/api", "shop/lead"})
    assert {"api", "m1"} <= said and "ui" not in said  # hovered: its own always
    assert space.rank(nodes["shop/api"], {"shop/api"}) < space.rank(nodes["shop/lead"], {"shop/api", "shop/lead"})
    assert space.rank(nodes["shop/lead"], set()) == G.RANKS["lead"] and space.rank(nodes[G.YOU], set()) == G.RANKS["lead"]
    nodes["shop/api"].state = "working"
    assert space.rank(nodes["shop/api"], set()) == G.RANKS["working"] < space.rank(
        G.Node("/x", "", "x", False, 0, 0, 0), set())
    nodes["shop/lead"].state = "needs"
    assert space.rank(nodes["shop/lead"], set()) == G.RANKS["needs"]  # a lead that needs you: as needs you
    nodes["shop/lead"].state = "idle"
    space.hovered = None
    space.labels = {}  # the team's name out of the way (it comes back below)
    nodes["shop/api"].x, nodes["shop/api"].y = nodes["shop/ui"].x + 200, nodes["shop/ui"].y  # apart again
    spots = {runs[0][0]: spot for _, runs, spot, _ in space.word_spots(clock(), list(nodes.values()), set())}
    api = nodes["shop/api"]
    api.x = nodes["shop/ui"].x
    api.y += spots["ui"].top() + 1 - spots["api"].bottom()  # api's model line on ui's name, its name clear of it
    said = words(set())
    assert {"ui", "m2", "api"} <= said and "m1" not in said  # its model line goes, its name stays
    space.labels = {"shop": QRectF(spots["ui"])}  # a team's name where ui's name is: ui's words go
    assert "ui" not in words(set())


def snapshot(*views, said=None, lone=()):
    """Teams (team_view) and the list's rows (lone_row: each with its session)."""
    def state(view):
        people = [teams.Member(m.name, "", lead=m.lead) for m in view.members]
        return SimpleNamespace(said=list((said or {}).get(view.name, [])),
                               team=teams.new_team(view.name, view.project, "", people, peers=view.peers))

    return SimpleNamespace(view=SimpleNamespace(teams=list(views), sessions=[row for row, _ in lone]),
                           team_states={v.name: state(v) for v in views},
                           sessions={row.id: session for row, session in lone})


def lone_row(sid, title="Fix the login form", tone="working", *, open=True, team=None, hidden=False, cli="claude",
             model="claude-sonnet-5-5", effort="high", fell_back="", project="web-app",
             last_prompt="", last_action=""):
    """A row of the list (SessionView's fields the space reads) and its session."""
    row = SimpleNamespace(id=sid, open=open, team=team, hidden=hidden, title=title, project=project, cli=cli,
                          state=tone, label=tone, tone=tone)
    return row, SimpleNamespace(model=model, fell_back=fell_back, effort=effort,
                                last_prompt=last_prompt, last_action=last_action, live_state="",
                                exit=Exit.RUNNING if open else Exit.CLEAN)


def member_view(name, tone="done", state="idle", **more):
    model = more.pop("model", "claude-sonnet-5-5")
    return VM.MemberView(name, name == "lead", "", f"id-{name}", state, state, tone, model=model, **more)


def team_view(name, *people, wires=(), peers=False):
    return VM.TeamView(name, "C:/work", "", len(people), 0, list(people), list(wires), [], peers=peers,
                       lead=None if peers else "lead")


def test_the_dashboards_teams_are_told_as_the_table_says_them(qapp):
    view = team_view("shop", member_view("lead", tone="working"), member_view("api", needs_you=True),
                     member_view("ui", effort="high", fell_back="opus 5.5 → sonnet 5.5 (overloaded)"),
                     member_view("tests", tone="to-continue-limit"), member_view("old", state="ended"),
                     member_view("web", cli="agy", model="gemini-4-neon-high"),
                     wires=[{"from": "api", "to": "ui", "count": 2}, {"from": "ui", "to": "api", "count": 1},
                            {"from": "lead", "to": teams.YOU, "count": 1}, {"from": "old", "to": "api", "count": 4}])
    told, links = G.members_of(snapshot(view))
    by = {m.name: m for m in told}
    assert set(by) == {"lead", "api", "ui", "tests", "web"}  # a closed member is not in the space
    assert [by[n].state for n in ("lead", "api", "ui", "tests")] == ["working", "needs", "idle", "stopped"]
    assert by["lead"].lead and by["api"].session == "id-api"
    assert by["ui"].model == VM.model_words(view.members[2]) + " ↓" and by["ui"].colour == look.AMBER
    assert by["api"].colour == look.TEXT and by["web"].cli == "agy" and by["web"].model == "Neon (High)"
    assert links == {G.pair("shop/api", "shop/ui"): ("bus", 3), G.pair("shop/lead", G.YOU): ("you", 1)}
    peers = team_view("pair", member_view("lead"), member_view("b"), peers=True)  # peers: nobody leads
    assert not any(m.lead for m in G.members_of(snapshot(peers))[0])


def test_open_lone_sessions_are_dots_of_their_own_tied_to_you_while_they_wait(qapp):
    rows = [lone_row("a", "Fix the login form on the settings page", "your-turn!"),
            lone_row("b", "Nightly report", "your-turn"), lone_row("c", "Refactor", "working", cli="agy",
                                                                     model="gemini-4-neon-high"),
            lone_row("d", "Ported", "to-continue-limit", fell_back="opus 5.5 → sonnet 5.5"),
            lone_row("e", "Aside", "aside"), lone_row("f", "", "done"),
            lone_row("x", "Closed", open=False), lone_row("y", "In a team", team="shop"),
            lone_row("z", "Hidden", hidden=True)]
    told, links = G.members_of(snapshot(lone=rows))
    by = {m.session: m for m in told}
    assert set(by) == {"a", "b", "c", "d", "e", "f"}  # open, in no team, not hidden
    assert all(m.team == "" and not m.lead and m.key == f"/{m.session}" for m in told)
    assert [by[k].state for k in "abcdef"] == ["needs", "waiting", "working", "stopped", "aside", "idle"]
    assert by["e"].activity == "bg command"
    assert by["a"].name == "Fix the login form on…" and len(by["a"].name) == G.LONE_MOST
    assert by["f"].name == "web-app"  # no title yet: its project
    assert by["b"].model == "sonnet 5.5 · high" and by["c"].model == "Neon (High)" and by["c"].cli == "agy"
    assert by["d"].model.endswith(" ↓") and by["d"].colour == look.AMBER and by["b"].colour == look.TEXT
    assert links == {G.pair("/a", G.YOU): ("you", 0), G.pair("/b", G.YOU): ("you", 0)}  # waits for you: tied
    space, clock = made(qapp, told, links)
    run(space, clock)
    assert space.teams() == [] and space.tint("") == G.LONE_TINT and "" not in space.tints  # no team: no tint
    assert {link.kind for link in space.space.links.values()} == {"you"}  # free: no kin, no lead
    space.grab()
    assert space.labels == {}  # no team's name over them
    rows[1] = lone_row("b", "Nightly report", "working")  # at work again: its tie goes
    told, links = G.members_of(snapshot(lone=rows))
    space.set_members(told, links)
    assert set(space.space.links) == {G.pair("/a", G.YOU)}
    space.chosen = "/b"
    assert space.footer_words() == "Nightly report"  # no team before its name
    first = space.space.nodes["/a"]
    told, links = G.members_of(snapshot(lone=[*rows, lone_row("g", "New one", "working")]))
    space.set_members(told, links)
    born = space.space.nodes["/g"]
    assert math.hypot(born.x - first.x, born.y - first.y) > 40  # on its own: not by another lone one, as by a team's


def test_the_last_word_of_a_session_that_closes_is_seen(qapp):
    """Done, and closed, both new in one look."""
    whole, left = team_view("shop", member_view("lead"), member_view("api")), team_view("shop", member_view("lead"))
    said = [teams.Message(T0, "lead", "api", "go")]
    panel, heard, clock = G.TeamsSpace("#d97757"), [], Clock()
    panel.told.connect(lambda a, b: heard.append((a, b)))
    panel.space.now = clock
    panel.resize(640, 420)
    panel.show()
    panel.set(snapshot(whole, said={"shop": said}))
    run(panel.space, clock)
    ids = {n.name: n.session for n in panel.space.space.alive()}
    said.append(teams.Message(T0, "api", "lead", "done"))
    panel.set(snapshot(left, said={"shop": said}))
    assert [(g.a, g.b) for g in panel.space.flows.going] == [("shop/api", "shop/lead")] and heard == [(ids["api"], ids["lead"])]
    for _ in range(80):
        clock.at += 0.016
        panel.space.on_frame()
    (going,) = panel.space.flows.going
    assert "shop/api" not in panel.space.space.nodes and going.frame.boxes  # its head is gone, its word is under way
    run(panel.space, clock)
    assert not panel.space.flows.going
    panel.deleteLater()


def test_new_messages_fly_and_the_first_look_only_takes_note(qapp):
    view = team_view("shop", member_view("lead"), member_view("api"))
    said = [teams.Message(T0, "lead", "api", "go")]
    seen = G.Messages()
    told, _ = G.members_of(snapshot(view))
    assert seen.new(snapshot(view, said={"shop": said}), told) == []
    said += [teams.Message(T0, "api", teams.YOU, "done?"), teams.Message(T0, "lead", "ghost", "?"),
             teams.Message(T0, teams.TABMANCER, "lead", "start"), teams.Message(T0, "api", "api", "note")]
    assert seen.new(snapshot(view, said={"shop": said}), told) == [("shop/api", G.YOU), (G.YOU, "shop/lead")]
    assert seen.new(snapshot(view, said={"shop": said}), told) == []
    seen.new(snapshot(), [])
    assert seen.seen == {}


def test_a_new_message_is_told_by_the_sessions_it_is_between(qapp):
    """The List has its faces by session: a message flies there too."""
    view = team_view("shop", member_view("lead"), member_view("api"))
    said = [teams.Message(T0, "lead", "api", "go")]
    panel, heard = G.TeamsSpace("#d97757"), []
    panel.told.connect(lambda a, b: heard.append((a, b)))
    panel.set(snapshot(view, said={"shop": said}))
    assert heard == []
    ids = {n.name: n.session for n in panel.space.space.alive()}
    said += [teams.Message(T0, "api", "lead", "done"), teams.Message(T0, teams.YOU, "api", "thanks")]
    panel.set(snapshot(view, said={"shop": said}))
    assert ids["lead"] and heard == [(ids["api"], ids["lead"]), ("", ids["api"])]
    panel.deleteLater()


def test_the_teams_panel_shows_the_space_and_the_cards_while_too_narrow(qapp):
    panel = G.TeamsSpace(look.ACCENT if hasattr(look, "ACCENT") else "#d97757")
    panel.resize(400, 300)
    panel.show()
    qapp.processEvents()
    view = team_view("shop", member_view("lead"), member_view("api", tone="working"))
    panel.set(snapshot(view))
    assert not panel.cards_shown() and panel.space.isVisible() and panel.teams.cards == []
    assert panel.count() == 1 and panel.none.isHidden()
    panel.resize(G.NARROW.width() - 10, 300)
    qapp.processEvents()
    assert panel.cards_shown() and [c.name for c in panel.teams.cards] == ["shop"]
    assert not panel.space.isVisible() and not panel.space.breaths.isActive()
    panel.set(snapshot(view, team_view("docs", member_view("lead"))))  # fed while shown
    assert [c.name for c in panel.teams.cards] == ["shop", "docs"]
    panel.resize(400, 300)
    qapp.processEvents()
    assert not panel.cards_shown()
    panel.resize(400, G.NARROW.height() - 10)  # too low, as too narrow
    qapp.processEvents()
    assert panel.cards_shown()
    panel.resize(400, 300)
    qapp.processEvents()
    assert panel.count_words() == "2"  # shop and docs
    panel.set(snapshot(view, lone=[lone_row("a"), lone_row("b")]))
    assert panel.lone() == 2 and panel.count_words() == "1 team · 2 lone"
    panel.set(snapshot(lone=[lone_row("a")]))
    assert panel.count_words() == "1 lone"
    panel.set(snapshot())
    assert not panel.none.isHidden() and panel.none.text() == rail.NO_TEAMS and panel.count() == 0
    assert panel.count_words() == ""
    panel.set_motion("off")
    assert panel.space.mode == "off"


def test_the_still_picture_draws_every_state(qapp):
    shown = members(states={"lead": "working", "api": "needs", "ui": "stopped"}, cli={"ui": "agy", "tests": "codex"})
    space, clock = made(qapp, shown, {G.pair("shop/api", "shop/ui"): ("bus", 2), G.pair("shop/lead", G.YOU): ("you", 1)})
    run(space, clock)
    space.chosen = "shop/api"
    image = space.grab().toImage()
    red = QColor(look.RED)
    spot = screen(space, "shop/api")
    r = (space.space.nodes["shop/api"].radius + 3) * space.cam.s
    quarters = set()  # the ring is a thin smoothed line: looked for all round it, a pixel in or out
    for step in range(72):
        a = step * math.pi / 36
        for out in (-1, 0, 1):
            c = image.pixelColor(round(spot.x() + (r + out) * math.cos(a)), round(spot.y() + (r + out) * math.sin(a)))
            if abs(c.red() - red.red()) < 60 and c.red() > 120 and c.green() < 120:
                quarters.add(step // 18)
    assert len(quarters) >= 3, quarters  # red when still, all round (a word may sit on a piece of it)
    assert space.size() == QSize(640, 420)


def test_a_lone_session_takes_its_projects_own_bright_hue(qapp):
    rows = [lone_row("a", "Fix the login", "your-turn", project="web-app"),
            lone_row("b", "Rename helpers", "working", project="web-app"),
            lone_row("c", "Docs pass", "working", project="api-docs"), lone_row("d", "Scratch", "working", project="")]
    told, links = G.members_of(snapshot(team_view("shop", member_view("lead"), member_view("api")), lone=rows))
    assert {m.session: m.project for m in told if not m.team} == {"a": "web-app", "b": "web-app", "c": "api-docs",
                                                                 "d": ""}
    space, clock = made(qapp, told, links)
    run(space, clock)
    nodes = space.space.nodes
    hue = {k: space.colour_of(nodes[f"/{k}"]) for k in "abcd"}
    assert hue["a"] == hue["b"] != hue["c"]  # one project, one hue; another its own
    assert hue["a"] in G.LONE_TINTS and hue["c"] in G.LONE_TINTS and hue["d"] == G.LONE_TINT  # none: grey
    assert space.colour_of(nodes["shop/api"]) == space.tint("shop")  # a team's members: its tint
    assert not set(G.LONE_TINTS) & set(G.TINTS) and look.RED not in G.LONE_TINTS
    for tone in G.LONE_TINTS:  # none near the red of needs-you
        assert sum(abs(QColor(tone).getRgb()[i] - QColor(look.RED).getRgb()[i]) for i in range(3)) > 120, tone
    image = space.grab().toImage()  # drawn in its hue
    a = screen(space, "/a")
    under = a.y() + nodes["/a"].radius * space.cam.s * 0.55  # its head, under its face
    drawn = image.pixelColor(round(a.x() * image.devicePixelRatio()), round(under * image.devicePixelRatio()))
    want = QColor(faces.head_colour(hue["a"], nodes["/a"].state))
    assert sum(abs(x - y) for x, y in zip(drawn.getRgb()[:3], want.getRgb()[:3], strict=True)) < 30
    rows[2] = lone_row("c", "Docs pass", "working", project="web-app")  # moved to web-app: its hue goes with it
    told, links = G.members_of(snapshot(lone=rows))
    space.set_members(told, links)
    assert space.colour_of(nodes["/c"]) == hue["a"]


def test_before_the_first_reading_it_says_it_is_reading_not_that_there_are_no_teams(qapp, monkeypatch):
    said = []

    class Recording(QPainter):
        def drawText(self, *args):
            said.append(args[-1])
            return super().drawText(*args)

    monkeypatch.setattr(G, "QPainter", Recording)
    space, _ = made(qapp)
    space.grab()
    assert G.READING in said and G.NO_TEAMS not in said and not space.read
    said.clear()
    space.set_members([], {}, 0)
    space.grab()
    assert space.read and G.NO_TEAMS in said and G.READING not in said


def test_pinning_locks_node_in_place_and_drag_does_not_auto_pin(qapp):
    space, clock = made(qapp, members())
    space.set_canvas_mode(True)
    run(space, clock)

    pin_events = []
    space.pins_changed.connect(pin_events.append)

    # Explicit pin_session locks position against layout forces
    assert space.pin_session("shop-api-id") is True
    assert space.is_pinned("shop-api-id") is True
    api = space.space.nodes["shop/api"]
    px, py = api.x, api.y
    space.space.wake(1.0)
    for _ in range(15):
        space.space.tick()
    assert api.x == pytest.approx(px) and api.y == pytest.approx(py)
    assert not space.grab().isNull()  # amber pin badge renders cleanly

    # Dragging an unpinned node in Canvas Space does NOT auto-pin it
    start = screen(space, "shop/ui").toPoint()
    dest = start + QPoint(55, 25)
    QTest.mousePress(space, Qt.MouseButton.LeftButton, pos=start)
    space.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(dest), QPointF(),
                                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    for _ in range(8):
        clock.at += 0.016
        space.on_frame()
    QTest.mouseRelease(space, Qt.MouseButton.LeftButton, pos=dest)
    assert space.is_pinned("shop-ui-id") is False
    assert "shop-ui-id" not in space.pinned_positions

    # Dragging an already-pinned node keeps it pinned and updates its saved coordinates
    api_start = screen(space, "shop/api").toPoint()
    api_dest = api_start + QPoint(35, -20)
    QTest.mousePress(space, Qt.MouseButton.LeftButton, pos=api_start)
    space.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(api_dest), QPointF(),
                                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    for _ in range(8):
        clock.at += 0.016
        space.on_frame()
    QTest.mouseRelease(space, Qt.MouseButton.LeftButton, pos=api_dest)
    assert space.is_pinned("shop-api-id") is True
    assert space.pinned_positions["shop-api-id"][0] != pytest.approx(px, abs=1.0)

    # Restoring pins in a fresh GraphSpace spawns the node right at its saved coordinates
    saved = dict(space.pinned_positions)
    fresh, fresh_clock = made(qapp)
    fresh.set_canvas_mode(True)
    fresh.set_pinned_positions(saved)
    fresh.set_members(members())
    run(fresh, fresh_clock)
    assert fresh.space.nodes["shop/api"].pinned is True
    assert fresh.space.nodes["shop/api"].x == pytest.approx(saved["shop-api-id"][0], abs=0.2)
    assert fresh.space.nodes["shop/api"].y == pytest.approx(saved["shop-api-id"][1], abs=0.2)

    # Unpin single and unpin_all release nodes back to physics
    assert fresh.unpin_session("shop-api-id") is True
    assert not fresh.is_pinned("shop-api-id") and not fresh.space.nodes["shop/api"].pinned
    assert fresh.pin_session("shop-ui-id") is True
    assert fresh.unpin_all() == 1
    assert fresh.pinned_positions == {} and all(not n.pinned for n in fresh.space.nodes.values())


def test_activity_msg_alone_does_not_fire_packet_pulse(qapp):
    """Message flights come from Messages.new(), not from the 'Msg → peer' activity string alone."""
    space, clock = made(qapp, members(states={"api": "working"}))
    run(space, clock)
    assert space.flights == []

    updated = [
        G.Member("shop", "lead", True, "idle", "claude", "opus", session="shop-lead-id"),
        G.Member("shop", "api", False, "working", "claude", "opus", session="shop-api-id", activity="Msg → ui"),
        G.Member("shop", "ui", False, "idle", "claude", "opus", session="shop-ui-id"),
        G.Member("shop", "tests", False, "idle", "claude", "opus", session="shop-tests-id"),
    ]
    space.set_members(updated)
    assert space.flights == []
    assert space.space.nodes["shop/api"].activity == "Msg → ui"
    spots = space.word_spots(clock(), list(space.space.nodes.values()), set())
    api_words = ["".join(r[0] for r in runs) for n, runs, _, _ in spots if n.key == "shop/api"]
    assert "messaging" in api_words
    assert not space.grab().isNull()


def test_your_shot_flies_once_comes_to_rest_and_respects_motion(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    space.grab()

    assert space.shoot_to_session("shop-api-id", "#d97757") is True
    assert [g.kind for g in space.flows.going] == ["own"] and space.frames.isActive()
    going = space.flows.going[0]
    for _ in range(25):
        clock.at += 0.03
        space.on_frame()
    assert space.flight_rects() and not space.grab().isNull()
    run(space, clock)
    assert going.landed and space.flows.going == [] and space.space_rings == [] and not space.frames.isActive()

    # send(YOU, b) is yours too
    space.send(G.YOU, "shop/ui")
    assert [g.kind for g in space.flows.going] == ["own"]

    # Calm mode clears what flies, and yours only stands on its way for a moment; off mode does nothing
    space.set_motion("calm")
    assert space.flows.going == [] and space.smoke == []
    assert space.shoot_to_session("shop-tests-id", "#d97757") is True
    assert [g.flow.still for g in space.flows.going] == [True]
    assert space.space.links[G.pair(G.YOU, "shop/tests")].lit_at == -math.inf

    space.set_motion("off")
    assert space.shoot_to_session("shop-api-id", "#d97757") is False


def test_large_dense_team_spreads_cleanly_and_header_clears_top_node(qapp):
    """A 9-member team with dense bus links automatically scales spacing so nodes & labels breathe
    and the team header sits cleanly above the highest node without overlapping it."""
    names = ("lead", "api", "ui", "tests", "docs", "infra", "data", "ops", "qa")
    shown = [
        G.Member("big", n, n == "lead", "working" if n == "api" else "idle", "claude", "opus 5.5 · high",
                 session=f"big-{n}")
        for n in names
    ]
    links = {G.pair(f"big/{a}", f"big/{b}"): ("bus", 3)
             for i, a in enumerate(names[1:]) for b in names[i + 2:i + 5]}
    space, clock = made(qapp, shown, links, size=(1100, 720))
    space.set_canvas_mode(True)
    run(space, clock)

    nodes = [n for n in space.space.alive() if n.team == "big"]
    lead = space.space.nodes["big/lead"]
    mates = [n for n in nodes if not n.lead]
    avg_dist = sum(math.hypot(n.x - lead.x, n.y - lead.y) for n in mates) / len(mates)
    assert avg_dist >= 70.0
    min_pair = min(math.hypot(a.x - b.x, a.y - b.y) for i, a in enumerate(nodes) for b in nodes[i + 1:])
    assert min_pair >= 38.0

    space.grab()
    hdr = space.labels["big"]
    top_y = min(space.to_screen(n.x, n.y - n.radius).y() for n in nodes)
    assert hdr.bottom() < top_y - 6.0


def test_lifecycle_spawn_and_departure_animations_respect_cold_load_and_live_state(qapp):
    """Cold load suppresses spawn bursts; subsequent live spawns (including first session after an empty
    startup, or resuming a closed node) emit warp-in rings and stardust, while closed history nodes stay
    quiet. Live departures emit dissolving puffs and settle cleanly to rest."""
    # Cold load with existing sessions emits zero spawn rings/smoke
    space, clock = made(qapp, members())
    assert space.space_rings == [] and space.smoke == []
    run(space, clock)

    # Adding a closed (dormant) node stays quiet
    space.set_members([
        *members(),
        G.Member("", "old-task", False, "idle", "claude", "closed · 2h", session="old-1", project="web-app", live=False),
    ])
    assert space.space_rings == [] and space.smoke == []
    run(space, clock)

    # Resuming that dormant node (live: False -> True) emits arrival warp-in FX
    space.set_members([
        *members(),
        G.Member("", "old-task", False, "idle", "claude", "sonnet 5.5", session="old-1", project="web-app", live=True),
    ])
    assert len(space.space_rings) == 2 and len(space.smoke) >= 5 and space.frames.isActive()
    clock.at += 0.12
    space.on_frame()
    assert space.flight_rects()
    assert not space.grab().isNull()
    run(space, clock)
    assert space.space_rings == [] and space.smoke == []

    # Live -> closed in All-nodes mode emits a dashed departure ring without dropping the node
    space.set_members([
        *members(),
        G.Member("", "old-task", False, "idle", "claude", "closed · now", session="old-1", project="web-app", live=False),
    ])
    assert "/old-1" in space.space.nodes and space.space.nodes["/old-1"].live is False
    assert len(space.space_rings) == 1 and space.space_rings[0].dashed is True
    assert len(space.smoke) >= 4
    run(space, clock)

    # Removing a live node emits dissolving departure FX and drops it after VANISH
    space.set_members(members(names=("lead", "api", "ui")))
    assert len(space.space_rings) == 1 and not space.space_rings[0].dashed
    assert len(space.smoke) >= 4
    clock.at += 0.10
    space.on_frame()
    assert not space.grab().isNull()
    run(space, clock)
    assert "shop/tests" not in space.space.nodes
    assert space.space_rings == [] and space.smoke == [] and not space.frames.isActive()

    # Empty startup followed by first live session animates its arrival
    empty, eclock = made(qapp)
    empty.set_members([], {}, 0)
    assert empty.read is True and empty.space_rings == []
    empty.set_members([G.Member("", "first-run", False, "working", "agy", "Neon (High)", session="s-first", live=True)])
    assert len(empty.space_rings) == 2 and len(empty.smoke) >= 6 and empty.frames.isActive()
    run(empty, eclock)
    assert empty.space_rings == [] and empty.smoke == []


def test_lifecycle_state_pings_and_active_pulses(qapp):
    """Transitioning into working, aside, or needs emits bounded state-tinted rings that clear cleanly."""
    space, clock = made(qapp, members())
    space.set_canvas_mode(True)
    run(space, clock)
    space.grab()

    # idle -> working: blue active ignition ring
    space.set_members(members(states={"api": "working"}))
    assert len(space.space_rings) == 1 and space.space_rings[0].colour == look.BLUE
    assert space.frames.isActive()
    clock.at += 0.08
    space.on_frame()
    assert not space.grab().isNull()
    run(space, clock)

    # idle -> aside: dashed cyan pulse
    space.set_members(members(states={"api": "working", "ui": "aside"}))
    assert len(space.space_rings) == 1
    assert space.space_rings[0].colour == look.CYAN and space.space_rings[0].dashed is True
    run(space, clock)

    # working -> needs: dual red radar beckon rings + glint sparks
    space.set_members(members(states={"api": "needs", "ui": "aside"}))
    assert len(space.space_rings) == 2 and space.space_rings[0].colour == look.RED
    assert len(space.smoke) >= 4
    clock.at += 0.20
    space.on_frame()
    assert space.flight_rects()
    assert not space.grab().isNull()
    run(space, clock)
    assert space.space_rings == [] and space.smoke == []


def test_lone_to_team_migration_glides_and_emits_fusion_fx(qapp):
    """Moving a lone session into a team preserves its world coordinates without a shrinking duplicate,
    emits team-tinted fusion rings, lights the new lead link, and respects calm/off motion modes."""
    lone = G.Member("", "worker", False, "idle", "claude", "sonnet 5.5", session="lone-1", project="shop", live=True)
    space, clock = made(qapp, [G.Member("shop", "lead", True, "idle", "claude", "opus 5.5", session="lead-1"), lone])
    space.set_canvas_mode(True)
    run(space, clock)
    x0, y0 = space.space.nodes["/lone-1"].x, space.space.nodes["/lone-1"].y

    # Migrate lone-1 into shop/api
    space.set_members([
        G.Member("shop", "lead", True, "idle", "claude", "opus 5.5", session="lead-1"),
        G.Member("shop", "api", False, "idle", "claude", "sonnet 5.5", session="lone-1", project="shop", live=True),
    ])
    assert "/lone-1" not in space.space.nodes
    joined = space.space.nodes["shop/api"]
    assert joined.x == pytest.approx(x0) and joined.y == pytest.approx(y0)
    assert joined.born == -math.inf  # no shrink/regrow pop
    assert len(space.space_rings) == 2 and len(space.smoke) >= 4
    lead_link = space.space.links[G.pair("shop/lead", "shop/api")]
    assert lead_link.lit_at == clock.at
    clock.at += 0.16
    space.on_frame()
    assert not space.grab().isNull()
    run(space, clock)
    assert space.space_rings == [] and space.smoke == []

    # Calm and off modes suppress lifecycle rings/particles completely
    space.set_motion("calm")
    space.set_members([
        G.Member("shop", "lead", True, "needs", "claude", "opus 5.5", session="lead-1"),
        G.Member("shop", "api", False, "working", "claude", "sonnet 5.5", session="lone-1", project="shop", live=True),
        G.Member("", "extra", False, "idle", "claude", "sonnet 5.5", session="extra-1", live=True),
    ])
    assert space.space_rings == [] and space.smoke == []
    space.set_motion("off")
    space.set_members([G.Member("shop", "lead", True, "idle", "claude", "opus 5.5", session="lead-1")])
    assert space.space_rings == [] and space.smoke == []


def test_send_from_you_fires_without_you_node_and_dedups_recent_shot(qapp):
    """YOU -> member shots fire via bottom-center fallback even when YOU is absent from space.nodes,
    and poll-driven send(YOU, b) skips duplicating an immediate shoot_to_session() within 3s."""
    space, clock = made(qapp, members())
    run(space, clock)

    # Remove YOU node explicitly (as when no YOU anchor is present) and send YOU -> shop/lead
    space.space.nodes.pop(G.YOU, None)
    space.space.links = {k: v for k, v in space.space.links.items() if G.YOU not in k}
    space.send(G.YOU, "shop/lead")
    assert len(space.flows.going) == 1 and space.frames.isActive()
    clock.at += 0.25
    space.on_frame()
    assert not space.grab().isNull()
    run(space, clock)
    assert space.flows.going == [] and space.smoke == []

    # Quick-reply shoot_to_session followed shortly by Messages.new() send(YOU, ...) must not double-fire
    assert space.shoot_to_session("shop-api-id", "#d97757") is True
    assert len(space.flows.going) == 1
    clock.at += 0.5
    space.send(G.YOU, "shop/api")
    assert len(space.flows.going) == 1  # deduplicated
    run(space, clock)

    # After cooldown expires, send(YOU, shop/api) fires normally
    clock.at += 3.1
    space.send(G.YOU, "shop/api")
    assert len(space.flows.going) == 1
    run(space, clock)


def test_messages_broadcast_to_all_fans_out_to_every_open_member(qapp):
    """Broadcasts to 'all' in Messages.new() fan out to every open peer; 'Msg → all' activity alone does not."""
    view = team_view("shop", member_view("lead"), member_view("api"), member_view("ui"), member_view("tests"))
    seen = G.Messages()
    told, _ = G.members_of(snapshot(view))
    assert seen.new(snapshot(view, said={"shop": []}), told) == []

    said = [teams.Message(T0, "lead", "all", "sync up")]
    emitted = seen.new(snapshot(view, said={"shop": said}), told)
    assert emitted == [
        ("shop/lead", "shop/api"),
        ("shop/lead", "shop/tests"),
        ("shop/lead", "shop/ui"),
    ]

    # Live 'Msg -> all' activity string alone must not fire duplicate flights
    space, clock = made(qapp, members())
    run(space, clock)
    space.set_members([
        G.Member("shop", "lead", True, "working", "agy", "Neon (High)", session="shop-lead-id", activity="Msg → all"),
        G.Member("shop", "api", False, "idle", "agy", "Neon (High)", session="shop-api-id"),
        G.Member("shop", "ui", False, "idle", "agy", "Neon (High)", session="shop-ui-id"),
        G.Member("shop", "tests", False, "idle", "agy", "Neon (High)", session="shop-tests-id"),
    ])
    assert space.flights == []
    run(space, clock)


def test_link_lit_glow_renders_dynamically_over_static_cache(qapp, monkeypatch):
    """Glowing links (link.lit_at) render in the dynamic draw_auras pass over cached draw_under,
    keep flying() active until GLOW_SECONDS elapses, and expose dirty rects in flight_rects(). With the comets of before only."""
    monkeypatch.setenv("TABMANCER_FLOW", "0")
    space, clock = made(qapp, members())
    run(space, clock)
    before_img = space.grab().toImage()  # populates static self.cache
    assert space.cache is not None and not space.full

    # Send message and advance past flight landing + ripples, while link glow is still active
    space.send("shop/lead", "shop/api")
    flight = space.flights[0]
    link = space.space.links[G.pair("shop/lead", "shop/api")]
    clock.at = flight.lands + 0.05
    space.on_frame()
    assert link.lit_at == flight.lands
    assert space.cache is not None and not space.full
    assert space.flying(clock()) is True
    assert space.flight_rects()

    # Dynamic aura pass draws visibly brighter pixels along the lit lead-to-api link over cached ground
    during_img = space.grab().toImage()
    pa = space.to_screen(space.space.nodes["shop/lead"].x, space.space.nodes["shop/lead"].y)
    pb = space.to_screen(space.space.nodes["shop/api"].x, space.space.nodes["shop/api"].y)
    mid_x = round((pa.x() + pb.x()) * 0.5 * during_img.devicePixelRatio())
    mid_y = round((pa.y() + pb.y()) * 0.5 * during_img.devicePixelRatio())
    diff = sum(
        abs(during_img.pixelColor(mid_x + dx, mid_y + dy).getRgb()[c]
            - before_img.pixelColor(mid_x + dx, mid_y + dy).getRgb()[c])
        for dx in (-1, 0, 1) for dy in (-1, 0, 1) for c in range(3)
    )
    assert diff > 30

    run(space, clock)
    assert not space.frames.isActive() and space.flying(clock()) is False


def test_lone_session_prompt_fires_user_shot_without_cold_load_spam_and_dedups(qapp):
    """Lone session last_prompt records silently on first sight, fires YOU -> /sid on subsequent prompt
    changes, prunes gone/closed sessions, and respects Quick Reply 3s dedup."""
    panel = G.TeamsSpace(look.ACCENT if hasattr(look, "ACCENT") else "#d97757")
    clock = Clock()
    panel.space.now = clock
    panel.resize(640, 420)
    panel.show()
    qapp.processEvents()

    # Cold load with an existing prompt sends nothing
    rows = [lone_row("s1", "API work", "working", cli="agy", model="gemini-4-neon-high", last_prompt="initial prompt")]
    panel.set(snapshot(lone=rows))
    assert panel.messages.seen_lone == {"s1": "initial prompt"}
    assert panel.space.flows.going == []

    # Subsequent poll with a new terminal prompt sends one to /s1
    rows[0] = lone_row("s1", "API work", "working", cli="agy", model="gemini-4-neon-high", last_prompt="add tests")
    panel.set(snapshot(lone=rows))
    assert [(g.a, g.b, g.kind) for g in panel.space.flows.going] == [(G.YOU, "/s1", "own")]
    run(panel.space, clock)

    # Quick Reply shoot_to_session + subsequent poll prompt update within 3s deduplicates cleanly
    assert panel.space.shoot_to_session("s1", "#d97757") is True
    assert len(panel.space.flows.going) == 1
    clock.at += 0.6
    rows[0] = lone_row("s1", "API work", "working", cli="agy", model="gemini-4-neon-high", last_prompt="quick reply")
    panel.set(snapshot(lone=rows))
    assert len(panel.space.flows.going) == 1
    run(panel.space, clock)

    # Closing/removing the lone session prunes it from seen_lone
    panel.set(snapshot(lone=[lone_row("s1", "API work", "done", open=False, last_prompt="quick reply")]))
    assert panel.messages.seen_lone == {}


def test_one_at_work_that_wrote_nothing_for_a_while_is_quiet_at_its_head():
    row, _ = lone_row("w1", "Auth work", "working")
    silent = Session("w1", None, exit=Exit.RUNNING, live_state="busy", last_action="Edit auth.ts",
                     last_active=datetime.now() - timedelta(minutes=12, seconds=5))
    view = team_view("shop", member_view("lead", tone="working"))
    snap = snapshot(view, lone=[(row, silent)])
    snap.sessions["id-lead"] = silent
    told = {m.key: m.activity for m in G.members_of(snap)[0]}
    assert told == {"/w1": "quiet · 12m", "shop/lead": "quiet · 12m"} and G.plain_words("quiet · 12m") == "quiet"
    silent.calling = True  # a long command: known to run
    assert G.members_of(snap)[0][0].activity == "Edit auth.ts"


def test_working_lone_and_team_nodes_show_live_activity_without_clipping(qapp):
    """Both lone working sessions and team working members carry last_action into Member.activity,
    measure accurately, and render the live activity label cleanly under working nodes."""
    rows = [
        lone_row("w1", "Auth work", "working", cli="agy", model="gemini-4-neon-high", last_action="Edit agy.py"),
        lone_row("i1", "Idle task", "done", cli="claude", last_action="Read stale.py"),
    ]
    view = team_view("shop", member_view("lead", tone="working"))
    snap = snapshot(view, lone=rows)
    # Give team lead a live last_action in snap.sessions
    snap.sessions["id-lead"] = SimpleNamespace(last_action="Run pytest", live_state="", exit=Exit.RUNNING)
    told, links = G.members_of(snap)
    by = {m.key: m for m in told}
    assert by["/w1"].activity == "Edit agy.py"
    assert by["/i1"].activity == ""  # idle node does not display stale last_action
    assert by["shop/lead"].activity == "Run pytest"

    space, clock = made(qapp, told, links, size=(800, 520))
    run(space, clock)
    w1_node = space.space.nodes["/w1"]
    assert w1_node.half > w1_node.radius + 2
    spots = space.word_spots(clock(), list(space.space.nodes.values()), set())
    texts_by_key = {}
    for n, runs, _spot, _seen in spots:
        texts_by_key.setdefault(n.key, []).append("".join(r[0] for r in runs))
    assert "editing" in texts_by_key["/w1"]
    assert "testing" in texts_by_key["shop/lead"]
    space.hovered = "/w1"  # the command itself under the pointer
    spots = space.word_spots(clock(), list(space.space.nodes.values()), {"/w1"})
    assert "Edit agy.py" in ["".join(r[0] for r in runs) for n, runs, _, _ in spots if n.key == "/w1"]
    space.hovered = None
    assert not space.grab().isNull()


def test_multi_account_badges_populate_measure_update_and_paint_cleanly(qapp, tmp_path, monkeypatch):
    """Single-account sessions (account == '') leave measurements and labels unchanged; multi-account
    sessions carry account + profile color into Member and Node, invalidate cache on change, widen
    Node.measure() accurately, and paint crisp colored badges on both live and closed nodes offscreen."""
    from tabmancer.config import write_json

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    write_json("config.json", {
        "claude_accounts": [
            {"name": "Personal", "dir": str(tmp_path / "claude-personal"), "color": "#8B5CF6"},
            {"name": "Work", "dir": str(tmp_path / "claude-work"), "color": "#F97316"},
        ]
    })

    # Single-account baseline measurement
    plain = G.Node("/plain", "", "task", False, 0, 0, 0, model="sonnet 5.5")
    plain.measure()
    tagged = G.Node("/tagged", "", "task", False, 0, 0, 0, model="sonnet 5.5",
                    account="Work", account_color="#F97316")
    tagged.measure()
    assert plain.account == "" and plain.account_color == ""
    assert tagged.half > plain.half  # box widens to accommodate " · Work"

    # members_of() and lone_of() resolve account & configured profile color for team + lone + closed nodes
    r_work, s_work = lone_row("s-work", "Backend API", "working", model="claude-sonnet-5-5", project="api")
    s_work.account = "Work"
    r_pers, s_pers = lone_row("s-pers", "Side tool", "done", open=False, model="claude-sonnet-5-5", project="app")
    s_pers.account = "Personal"
    r_plain, _s_plain = lone_row("s-plain", "Default", "done", model="claude-sonnet-5-5", project="misc")

    view = team_view("shop", member_view("lead", tone="working"), member_view("old", state="ended"))
    snap = snapshot(view, lone=[(r_work, s_work), (r_pers, s_pers), (r_plain, _s_plain)])
    snap.sessions["id-lead"] = SimpleNamespace(last_action="Edit app.py", live_state="", account="Work", exit=Exit.RUNNING)
    snap.sessions["id-old"] = SimpleNamespace(last_active=T0, account="Personal", exit=Exit.CLEAN)

    told, links = G.members_of(snap, include_recent=True)
    by = {m.key: m for m in told}
    assert by["/s-work"].account == "Work" and by["/s-work"].account_color == "#F97316"
    assert by["/s-pers"].account == "Personal" and by["/s-pers"].account_color == "#8B5CF6"
    assert by["/s-plain"].account == "" and by["/s-plain"].account_color == ""
    assert by["shop/lead"].account == "Work" and by["shop/lead"].account_color == "#F97316"
    assert by["shop/old"].account == "Personal" and by["shop/old"].account_color == "#8B5CF6"

    space, clock = made(qapp, told, links, size=(840, 540))
    space.set_canvas_mode(True)
    run(space, clock)
    assert space.space.nodes["/s-work"].account == "Work"
    assert space.space.nodes["/s-work"].account_color == "#F97316"

    spots = space.word_spots(clock(), list(space.space.nodes.values()), set())
    subs = {n.key: ["".join(r[0] for r in runs) for runs in [r for _n, r, _, _ in spots if _n.key == n.key]]
            for n in space.space.alive() if n.key != G.YOU}
    assert any(" · Work" in line for line in subs["/s-work"])
    assert any(" · Personal" in line for line in subs["/s-pers"])
    assert not any("Work" in line or "Personal" in line for line in subs["/s-plain"])

    img = space.grab().toImage()
    assert not img.isNull() and space.cache is not None

    # Verify the orange account pip renders on bottom-left of /s-work
    node_w = space.space.nodes["/s-work"]
    center = space.to_screen(node_w.x, node_w.y)
    pip_x = (center.x() - node_w.radius * 0.74) * img.devicePixelRatio()
    pip_y = (center.y() + node_w.radius * 0.74) * img.devicePixelRatio()
    orange = QColor("#F97316")
    found_pip = any(
        abs(img.pixelColor(round(pip_x) + dx, round(pip_y) + dy).red() - orange.red()) < 45
        and abs(img.pixelColor(round(pip_x) + dx, round(pip_y) + dy).green() - orange.green()) < 45
        for dx in range(-2, 3) for dy in range(-2, 3)
    )
    assert found_pip

    # Updating account/color in set_members invalidates cache and updates the node cleanly
    updated = [
        G.Member(m.team, m.name, m.lead, m.state, m.cli, m.model, m.colour, m.session, m.project,
                 live=m.live, context=m.context, activity=m.activity,
                 account=("Personal" if m.key == "/s-work" else m.account),
                 account_color=("#8B5CF6" if m.key == "/s-work" else m.account_color))
        for m in told
    ]
    space.set_members(updated, links)
    assert space.cache is None
    assert space.space.nodes["/s-work"].account == "Personal"
    assert space.space.nodes["/s-work"].account_color == "#8B5CF6"
    assert not space.grab().isNull()


def test_team_header_right_click_emits_team_menu_and_unstarted_members_show_in_all_nodes(qapp):
    """Right-clicking a team header (or unstarted member) emits team_menu_asked instead of background_menu;
    members_of(include_recent=True) shows placeholder nodes for unstarted members; team_has_closed detects
    closed/unstarted teammates; and asymmetric hud_margins shift aim_fit into the open sky."""
    from PySide6.QtGui import QContextMenuEvent

    view = team_view("shop", member_view("lead", tone="working"),
                     VM.MemberView("qa", False, "", "", "closed", "not started", "done", cli="claude"))
    snap = snapshot(view)
    told_live, _ = G.members_of(snap, include_recent=False)
    assert [m.key for m in told_live] == ["shop/lead"]

    told_all, links_all = G.members_of(snap, include_recent=True)
    by = {m.key: m for m in told_all}
    assert set(by) == {"shop/lead", "shop/qa"}
    assert by["shop/qa"].live is False and by["shop/qa"].session == "" and by["shop/qa"].model == "not started"

    space, clock = made(qapp, told_all, links_all, size=(1200, 760))
    space.set_canvas_mode(True)
    run(space, clock)
    assert space.team_has_closed("shop") is True
    assert space.team_has_closed("missing") is False

    space.grab()  # populate space.labels["shop"]
    team_menus: list[tuple[str, QPoint]] = []
    bg_menus: list[QPoint] = []
    space.team_menu_asked.connect(lambda t, pt: team_menus.append((t, pt)))
    space.background_menu.connect(bg_menus.append)

    hdr_pt = space.labels["shop"].center().toPoint()
    space.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, hdr_pt, space.mapToGlobal(hdr_pt)))
    assert len(team_menus) == 1 and team_menus[0][0] == "shop" and bg_menus == []

    # Right-clicking an unstarted placeholder node also asks for the team menu
    qa_pt = screen(space, "shop/qa").toPoint()
    space.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, qa_pt, space.mapToGlobal(qa_pt)))
    assert len(team_menus) == 2 and team_menus[1][0] == "shop" and bg_menus == []

    # Asymmetric HUD margins shift focused cluster left when RightHud occupies the right edge
    space.focus("shop")
    space.set_hud_margins(0.0, 0.0)
    space.aim_fit()
    cx_sym = space.aim.x
    space.set_hud_margins(0.0, 380.0)
    space.aim_fit()
    assert space.aim.x > cx_sym  # camera moves right so cluster shifts left into unobstructed sky


def test_resize_preserves_manual_pan_zoom_and_node_measure_includes_context(qapp):
    """Window resize must keep user pan/zoom intact when fitting is False; the context's percent, told only under the
    pointer, takes no room at rest."""
    space, _clock = two_teams(qapp, size=(900, 600))
    space.zoom_by(2.2)
    space.pan_to_world(space.aim.x + 140.0, space.aim.y - 80.0)
    space.snap_still()
    assert space.fitting is False
    saved_cam = (space.aim.x, space.aim.y, space.aim.s)

    vp_signals: list[bool] = []
    space.viewport_changed.connect(lambda: vp_signals.append(True))
    space.resize(740, 520)
    assert space.fitting is False
    assert (space.aim.x, space.aim.y, space.aim.s) == saved_cam
    assert vp_signals

    n_low = G.Node("t/a", "t", "a", False, 0.0, 0.0, 0.0, model="sonnet 5.5", live=True, context=0.20)
    n_high = G.Node("t/b", "t", "b", False, 0.0, 0.0, 0.0, model="sonnet 5.5", live=True, context=0.88)
    n_low.measure()
    n_high.measure()
    assert n_high.half == n_low.half


def test_unstarted_hover_click_pill_lock_and_live_refresh(qapp):
    """Unstarted placeholders emit node_hovered and open Team Card on lead click; set_pill_hovered keeps the
    hover highlight across leaveEvent; set_members refreshes hover state when hovered node flips live/dead."""
    from PySide6.QtCore import QEvent

    view = team_view("shop", VM.MemberView("lead", True, "", "", "closed", "not started", "done", cli="claude"),
                     member_view("api", tone="working"))
    snap = snapshot(view)
    told, links = G.members_of(snap, include_recent=True)
    space, clock = made(qapp, told, links, size=(960, 620))
    space.set_canvas_mode(True)
    run(space, clock)

    hovers: list[tuple[str, str, bool]] = []
    picked: list[tuple[str, str]] = []
    space.node_hovered.connect(lambda t, s, _pt, live, _c, _u, _i: hovers.append((t, s, live)))
    space.picked.connect(lambda t, s: picked.append((t, s)))

    # Hovering unstarted lead emits team with empty session; clicking unfocused unstarted lead emits picked('shop', '')
    hover(space, screen(space, "shop/lead"))
    assert hovers[-1] == ("shop", "", False)
    space.clicked(space.space.nodes["shop/lead"])
    assert picked == [("shop", "")]

    # Pill hover lock keeps node highlighted across GraphSpace leaveEvent and releases cleanly after
    hover(space, screen(space, "shop/api"))
    assert space.hovered == "shop/api"
    space.set_pill_hovered(True)
    space.leaveEvent(QEvent(QEvent.Type.Leave))
    assert space.hovered == "shop/api"
    space.set_pill_hovered(False)
    assert space.hovered is None

    # Re-hover shop/api, then flip live->False via set_members: node_hovered refreshes immediately
    hover(space, screen(space, "shop/api"))
    assert hovers[-1] == ("shop", "id-api", True)
    updated = [
        G.Member(m.team, m.name, m.lead, "idle", m.cli, "closed", m.colour, m.session, m.project, live=False)
        if m.key == "shop/api" else m
        for m in told
    ]
    space.set_members(updated, links)
    assert hovers[-1] == ("shop", "id-api", False)


def test_constellation_directional_ticks_and_a_high_context_at_rest(qapp):
    """Multi-member teams render lead->member energy ticks; a context at 85% is a bar that stands still."""
    view = team_view("shop", member_view("lead", tone="idle"), member_view("api", tone="idle"))
    snap = snapshot(view)
    told, links = G.members_of(snap, include_recent=False)
    boosted = [
        G.Member(m.team, m.name, m.lead, m.state, m.cli, m.model, m.colour, m.session, m.project,
                 live=True, context=0.88 if m.key == "shop/api" else 0.20)
        for m in told
    ]
    space, clock = made(qapp, boosted, links, size=(840, 560))
    space.set_canvas_mode(True)
    run(space, clock)

    assert space.breathing() is False  # nobody works: nothing moves
    assert not space.grab().isNull()

    space.set_motion("calm")
    assert space.breathing() is False
    assert not space.grab().isNull()


def test_search_matches_spotlight_dims_non_matches_and_rings_matches(qapp):
    """set_search_matches dims non-matching nodes/links to ~20%, keeps matched nodes bright & ringed, and clears."""
    ts = G.TeamsSpace("#d97757")
    ts.resize(840, 560)
    view = team_view("shop", member_view("lead", tone="idle"), member_view("api", tone="working"))
    ts.set(snapshot(view))
    ts.space.set_motion("full")
    ts.space.settle()

    ts.set_search_matches({"id-api"})
    assert ts.space.shade_aim(ts.space.space.nodes["shop/api"]) == 1.0
    assert ts.space.shade_aim(ts.space.space.nodes["shop/lead"]) == pytest.approx(0.20)
    assert ts.space.rank(ts.space.space.nodes["shop/api"], set()) == 0
    assert not ts.space.grab().isNull()

    ts.set_search_matches(None)
    assert ts.space.shade_aim(ts.space.space.nodes["shop/lead"]) == 1.0
    ts.deleteLater()
    qapp.processEvents()











def test_a_sentence_beside_a_command_says_what_the_work_is():
    said = {"Test the checkout": "testing", "Build the app": "building", "Check the types": "checking",
            "Install the packages": "installing", "Edit auth.ts": "editing", "Ponder it": "working", "": ""}
    assert {words: G.plain_words(words) for words in said} == said


def test_how_long_one_has_wanted_you_is_told_at_its_head_when_pointed_at(qapp):
    since = datetime.now() - timedelta(minutes=12, seconds=2)
    row, _ = lone_row("w1", "Auth work", "your-turn")
    waiting = Session("w1", None, exit=Exit.RUNNING, live_state="idle", since=since)
    snap = snapshot(team_view("shop", member_view("lead", tone="working"), member_view("api", needs_you=True)), lone=[(row, waiting)])
    snap.sessions["id-lead"] = Session("id-lead", None, exit=Exit.RUNNING, live_state="busy", since=since)
    snap.sessions["id-api"] = Session("id-api", None, exit=Exit.RUNNING, live_state="permission", since=since)
    told, links = G.members_of(snap)
    assert {m.key: m.since for m in told} == {"/w1": since, "shop/api": since, "shop/lead": None}
    space, clock = made(qapp, told, links, size=(800, 520))
    run(space, clock)
    nodes = space.space.nodes

    def under(key):
        spots = space.word_spots(clock(), list(nodes.values()), {key})
        return " | ".join("".join(run[0] for run in runs) for n, runs, _, _ in spots if n.key == key)

    assert not any("12m" in under(key) for key in ("/w1", "shop/api"))  # at rest it is not said
    space.hovered = "/w1"
    assert " · waiting 12m" in under("/w1")
    space.hovered = "shop/api"
    assert " · 12m" in under("shop/api") and "waiting" not in under("shop/api")
    space.hovered = None


def test_a_first_message_between_two_draws_only_the_lines_again(qapp):
    space, clock = made(qapp, members())
    run(space, clock)
    space.grab()
    kept = space.cache
    clock.at += 1.0
    space.tie("shop/api", "shop/tests", "bus")
    quick = space.grab().toImage()
    assert space.cache[0] is not kept[0] and space.cache[1:] == kept[1:]
    space.cache = None
    assert space.grab().toImage() == quick  # as if all of it had been drawn
    space.hovered = "shop/api"
    space.tie("shop/api", "shop/ui", "bus")  # the one under the pointer has its lines and words lit: all of it
    assert space.cache is None
