"""The space's links (desktop/graphspace.py): how much two said (width), who spoke last (the arrows), the lines between
teams and team-mates that only the pointer brings, their way round what stands there, the numbers on them, and the
signs of why a session stopped. Skipped without the desktop extra."""

import importlib
import math
import os
import time
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import combinations, pairwise
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QImage, QMouseEvent, QPainter, QPainterPath
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import teams
from tabmancer.desktop import faces, look, spaceacts, spacepixels
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.spacecanvas import NodeActionPill
from tabmancer.desktop.spacemessages import Unread, Wire
from tabmancer.desktop.spacetalk import Said

look.fonts_for_offscreen()
T0 = datetime(2026, 1, 5, 10, 0).astimezone()
NOW = T0.timestamp()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def full_motion(monkeypatch, qapp):
    monkeypatch.setattr(G, "motion", lambda: "full")
    yield
    for left in QApplication.topLevelWidgets():
        if isinstance(left, G.GraphSpace):
            left.close()
            left.deleteLater()
    qapp.processEvents()


def team(name, *mates):
    return [G.Member(name, n, n == "lead", session=f"{name}-{n}", model="sonnet 5.6") for n in ("lead", *mates)]


def world():
    return [*team("shop", "api", "ui"), *team("docs", "api", "ui"), *team("blog", "api"),
            G.Member("", "login", session="s1", project="web-app")]


def made(members, links=None):
    clock = [100.0]
    space = G.GraphSpace(now=lambda: clock[0])
    space.clock = lambda: NOW
    space.set_canvas_mode(True)
    space.resize(1200, 800)
    space.show()
    QApplication.processEvents()
    space.set_members(members, links)
    run(space, clock)
    return space, clock


def run(space, clock):
    for _ in range(2000):
        if not space.frames.isActive():
            return
        clock[0] += 0.016
        space.on_frame()
    raise AssertionError("still moving")


ACROSS = G.pair("shop/lead", "docs/lead")


def test_width_goes_in_steps_by_how_much_was_said(qapp):
    space, _ = made(world())
    widths = [space.width_of(G.Link("a", "b", "bus", 0.0, n)) for n in (0, 1, 4, 5, 19, 20, 49, 50, 5000)]
    assert widths == sorted(widths) and len(set(widths)) == 5
    assert min(b - a for a, b in pairwise(widths) if b != a) >= 0.3
    assert (space.width_of(G.Link("a", "b", "lead", 0.0, 5))
            > space.width_of(G.Link("a", "b", "cross", 0.0, 5))
            > space.width_of(G.Link("a", "b", "bus", 0.0, 5)))


def test_your_lines_brightness_falls_with_time():
    shares = [G.fresh_of(NOW - age, NOW) for age in (5, 1800, 4 * 3600, 3 * 86400)]
    assert shares == sorted(shares, reverse=True) and len(set(shares)) == 4
    assert shares[-1] < G.fresh_of(0.0, NOW) < shares[0]  # not known: between


def test_what_hover_says():
    said = [G.talk_words(12, NOW - age, NOW) for age in (5, 180, 7300, 200000)]
    assert said == ["12 · now", "12 · 3m ago", "12 · 2h ago", "12 · 2d ago"]
    assert G.talk_words(3, 0.0, NOW) == "3" and G.talk_words(0, 0.0, NOW) == ""


def test_a_link_between_teams_stands_as_long_as_it_is_told(qapp):
    members = world()
    space, _ = made(members, {ACROSS: Wire("cross", 12, NOW - 30, "shop/lead")})
    link = space.space.links[ACROSS]
    assert (link.kind, link.count, link.last, link.fresh) == ("cross", 12, "shop/lead", 1.0)
    assert not space.grab().isNull()
    before = {k: (n.x, n.y) for k, n in space.space.nodes.items()}
    space.set_members(members, {ACROSS: Wire("cross", 13, NOW, "docs/lead")})
    assert link.count == 13 and link.last == "docs/lead" and not space.space.running() and not space.full
    space.set_members(members, {})
    assert ACROSS not in space.space.links
    assert {k: (n.x, n.y) for k, n in space.space.nodes.items()} == before


def test_every_kind_of_link_draws_hovered_or_not(qapp, monkeypatch):
    told = []
    monkeypatch.setattr(G.GraphSpace, "_draw_ticks", lambda self, p, path, onward, *_: told.append(onward))
    space, clock = made(world(), {ACROSS: Wire("cross", 60, NOW, ACROSS[1]), ("/s1", "blog/api"): Wire("cross", 1, NOW, "/s1"),
                                  G.pair("shop/api", "shop/ui"): Wire("bus", 4, NOW - 90, "shop/api"),
                                  G.pair("shop/api", "shop/lead"): Wire("bus", 4, NOW, "shop/lead"),
                                  G.pair("shop/lead", G.YOU): Wire("you", 3, NOW, G.YOU)})
    space.set_related_links([("docs-api", "blog-lead")])
    run(space, clock)
    errors = []
    monkeypatch.setattr("sys.unraisablehook", errors.append)
    links = space.space.links

    def drawn(source):
        told.clear()
        space.brought = source
        space.cache = None
        space.grab()
        return sorted(told)

    standing = [link.last == link.a for link in links.values() if link.last and link.kind in ("lead", "you")]
    assert drawn(None) == sorted(standing) and len(standing) == 2  # none where nobody did, nor between teams
    mates = links[G.pair("shop/api", "shop/ui")]
    assert drawn("shop/ui") == sorted([*standing, mates.last == mates.a])
    space.brought = None
    for key in ("shop/lead", G.YOU, "/s1"):
        space.hovered = key
        space.redraw()
        assert not space.grab().isNull()
    assert errors == []


@pytest.mark.parametrize("bowed", [False, True])
@pytest.mark.parametrize("onward", [False, True])
def test_the_arrows_point_to_who_was_told(qapp, onward, bowed):
    drawn = []
    painter = SimpleNamespace(setPen=lambda pen: None, drawPolyline=lambda poly: drawn.append(list(poly)))
    path = QPainterPath(QPointF(0, 0))
    path.quadTo(QPointF(0, 180), QPointF(200, 160)) if bowed else path.lineTo(QPointF(200, 0))
    space, _ = made(world())
    space._draw_ticks(painter, path, onward, "#ffffff", 255, 1.0, 4.0)
    assert len(drawn) == 2
    for i, (back, tip, other) in enumerate(drawn):
        mid_x, mid_y = (back.x() + other.x()) / 2, (back.y() + other.y()) / 2
        vx, vy = tip.x() - mid_x, tip.y() - mid_y
        if not bowed:
            assert (vx > 0) if onward else (vx < 0)
        else:
            at = (0.46, 0.60)[i]
            at = at if onward else 1.0 - at
            p0, p1 = path.pointAtPercent(max(0.0, at - 0.01)), path.pointAtPercent(min(1.0, at + 0.01))
            tx, ty = (p1.x() - p0.x(), p1.y() - p0.y()) if onward else (p0.x() - p1.x(), p0.y() - p1.y())
            dot = (vx * tx + vy * ty) / (math.hypot(vx, vy) * math.hypot(tx, ty))
            assert dot > 0.95  # arrowhead aligns with the curve's tangent in both x and y

    # Short link (< 60 world units) gets a single arrow instead of two.
    drawn.clear()
    short = QPainterPath(QPointF(0, 0))
    short.lineTo(QPointF(40, 0))
    space._draw_ticks(painter, short, onward, "#ffffff", 255, 1.0, 4.0)
    assert len(drawn) == 1


# --- only while the pointer brings them ----------------------------------------------------------------------

MATES, ELSE, LONE = G.pair("shop/api", "shop/ui"), G.pair("docs/api", "blog/api"), G.pair("/s1", "shop/ui")


def talking(clock=NOW):
    return {ACROSS: Wire("cross", 38, clock - 240, "shop/lead"), G.pair("shop/api", "docs/ui"): Wire("cross", 2, clock - 90, "shop/api"),
            ELSE: Wire("cross", 3, clock - 60, "docs/api"), LONE: Wire("cross", 1, clock - 60, "/s1"),
            MATES: Wire("bus", 4, clock - 30, "shop/api"), G.pair("shop/lead", "shop/api"): Wire("lead", 5, clock - 30, "shop/api")}


def move(space, at):
    QApplication.sendEvent(space, QMouseEvent(QEvent.Type.MouseMove, at, space.mapToGlobal(at), Qt.MouseButton.NoButton,
                                              Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


def until(what, most=3000):
    for _ in range(most // 20):
        if what():
            return True
        QTest.qWait(20)
    return bool(what())


def head(space, key):
    n = space.space.nodes[key]
    return space.to_screen(n.x, n.y)


def test_a_space_nobody_points_at_shows_no_line_between_teams_or_mates(qapp):
    lines, _ = made(world(), talking())
    links = lines.space.links
    seen = lines.layer(lines.draw_under, 0.0).toImage()
    lines.space.links = {k: link for k, link in links.items() if link.kind not in G.SAID}
    assert len(lines.space.links) < len(links) and lines.layer(lines.draw_under, 0.0).toImage() == seen
    lines.space.links = links
    for link in (link for link in links.values() if link.kind in G.SAID):
        way = lines._link_path(link, lines.space.nodes[link.a], lines.space.nodes[link.b])
        for i in range(1, 20):  # nor can one be pointed at
            spot = way.pointAtPercent(i / 20)
            at = lines.to_screen(spot.x(), spot.y())
            assert lines.thread_at(at) is None and link.kind not in {lines.space.links[k].kind for k in lines.talk_at(at)}


@pytest.mark.parametrize("over, threads, links", [
    ("shop/ui", set(), {MATES, LONE}), ("shop/lead", {("docs", "shop"), ("/s1", "shop")}, {MATES}),
    ("shop", {("docs", "shop"), ("/s1", "shop")}, {MATES}), ("/s1", set(), {LONE}), ("blog/lead", {("blog", "docs")}, set())])
def test_a_session_brings_its_own_and_a_lead_or_the_name_all_of_the_teams(qapp, over, threads, links):
    space, clock = made(world(), talking())
    space.grab()
    still = space.cache[0].toImage()
    move(space, space.labels[over].center() if over in space.labels else head(space, over))
    assert space.lines() == (threads, links)
    run(space, clock)
    space.grab()
    assert space.cache[0].toImage() != still
    lit = {n.key for n in space.space.alive() if n.shade > 0.9}
    ends = {key for k in links for key in k} | {n.key for n in space.space.alive() if (n.team or n.key) in {s for k in threads for s in k}}
    assert ends <= lit and "blog/api" not in lit or over == "blog/lead"


def test_the_numbers_stand_on_what_the_pointer_brought(qapp, monkeypatch):
    space, _ = made(world(), talking())
    space.grab()
    said = []
    monkeypatch.setattr(G, "talk_words", lambda *what, real=G.talk_words: said.append(real(*what)) or said[-1])
    move(space, space.labels["shop"].center())
    space.cache = None
    space.grab()
    assert sorted(said) == ["1 · 1m ago", "4 · now", "40 · 1m ago"]  # two teams' talk is one: all of it, and its last


# --- a team with many links among its own ---------------------------------------------------------------------

MANY = ("api", "ui", "docs", "tests", "ios", "web", "perf", "data")


def crowd():
    """A lead and eight, everyone tied to everyone, and one of them to another team."""
    names = ["lead", *MANY]
    wires = {G.pair(f"shop/{a}", f"shop/{b}"): Wire("lead" if a == "lead" else "bus", 10 * i + j, NOW - 60 * (i + j), f"shop/{b}")
             for i, a in enumerate(names) for j, b in enumerate(names) if i < j}
    wires[G.pair("shop/api", "docs/ui")] = Wire("cross", 7, NOW - 90, "shop/api")
    return [*team("shop", *MANY), *team("docs", "api", "ui", "web")], wires


def under(space, key):
    """What is written under a face now."""
    lit = space.neighbours(space.hovered) if space.hovered else set()
    spots = space.word_spots(space.now(), list(space.space.nodes.values()), lit)
    return ["".join(run[0] for run in runs) for n, runs, _, _ in spots if n.key == key][1:]


@pytest.mark.parametrize("over", ["shop/lead", "shop/api"])
def test_in_a_crowd_a_head_brings_its_own_lines_and_the_faces_say_the_numbers(qapp, monkeypatch, over):
    members, wires = crowd()
    space, _ = made(members, wires)
    monkeypatch.setattr(space, "clock", lambda: NOW)
    space.grab()
    before = under(space, "shop/ui")
    move(space, head(space, over))
    threads, links = space.lines()
    assert not threads and links == {k for k, wire in wires.items() if over in k and wire.kind != "lead"}
    canvas = QImage(space.size(), QImage.Format.Format_ARGB32)
    painter = QPainter(canvas)
    assert space.draw_talk(painter, over, []) == []  # no number on a line
    painter.end()
    for other in ("ui", "web", "data"):
        wire = wires[G.pair(over, f"shop/{other}")]
        assert under(space, f"shop/{other}") == [G.talk_words(wire.count, wire.at, NOW)]
    assert (under(space, "docs/ui") == ["7 · 1m ago"]) == (over == "shop/api")
    space.leaveEvent(QEvent(QEvent.Type.Leave))
    assert under(space, "shop/ui") == before


def test_in_a_crowd_the_teams_name_brings_the_web_without_a_number(qapp):
    members, wires = crowd()
    space, _ = made(members, wires)
    space.grab()
    was = under(space, "shop/ui")
    move(space, space.labels["shop"].center())
    threads, links = space.lines()
    assert threads == {("docs", "shop")} and links == {k for k, wire in wires.items() if wire.kind == "bus"}
    canvas = QImage(space.size(), QImage.Format.Format_ARGB32)
    painter = QPainter(canvas)
    assert space.draw_talk(painter, "", []) == [] and under(space, "shop/ui") == was
    painter.end()
    assert {f"shop/{name}" for name in ("lead", *MANY)} <= space.lit()


def test_a_small_teams_numbers_stay_on_its_lines(qapp):
    names = ("lead", "api", "ui", "web")
    wires = {G.pair(f"shop/{a}", f"shop/{b}"): Wire("lead" if a == "lead" else "bus", 5, NOW - 60, f"shop/{a}") for a, b in combinations(names, 2)}
    space, _ = made(team("shop", *names[1:]), wires)
    space.grab()
    move(space, head(space, "shop/lead"))
    assert len(wires) == G.CROWD_FROM and not space.in_crowd("shop/lead") and not space.told_words()
    canvas = QImage(space.size(), QImage.Format.Format_ARGB32)
    painter = QPainter(canvas)
    assert len(space.draw_talk(painter, "shop/lead", [])) == len(wires)
    painter.end()


def test_the_last_message_stands_beside_a_crowded_team_not_on_it(qapp):
    members, wires = crowd()
    wires[G.pair("shop/lead", "shop/api")] = Wire("lead", 5, time.time() - 5, "shop/api")
    space, _ = made(members, wires)
    space.set_talk(lambda pairs: [Said("shop/api", "shop/lead", teams.Message(T0, "api", "lead", "The endpoints are ready."))])
    space.grab()
    move(space, head(space, "shop/lead"))
    space.show_note()
    assert space.note.isVisible() and not space.team_box("shop").intersects(QRectF(space.note.geometry()))


def test_the_menu_at_a_head_counts_what_is_drawn_and_in_a_crowd_a_face_twice(qapp):
    members, wires = crowd()
    space, _ = made(members, wires)
    space.grab()
    move(space, head(space, "shop/api"))
    ground = space.round_head("shop", "shop-api", space)
    assert ground.crowd and len(spaceacts.spots(ground, 224, 59)) > len(spaceacts.spots(replace(ground, crowd=False), 224, 59))
    boxes = [box.getRect() for box in ground.heads]
    face = next(box for box in boxes if box[0] < head(space, "shop/ui").x() < box[0] + box[2] and box[1] < head(space, "shop/ui").y() < box[1] + box[3])
    assert boxes.count(face) == 2
    far = space.space.links.pop(G.pair("shop/ui", "shop/web"))  # not drawn while the pointer is on another: no matter
    assert len(space.round_head("shop", "shop-api", space).links) == len(ground.links) and far.kind == "bus"


def test_the_menu_in_a_crowd_finds_the_free_spot_near_by_and_stays_there():
    head_, words = QRectF(480, 380, 40, 40), QRectF(470, 425, 60, 30)
    ring = [QRectF(500 + 95 * math.cos(turn) - 18, 400 + 95 * math.sin(turn) - 18, 36, 36)
            for turn in (math.radians(deg) for deg in (0, 45, 90, 135, 180, 225, 315))]  # a gap at the top
    ground = spaceacts.Ground(head_, words, ring, crowd=True, faces=ring)
    room, w, h = QRect(0, 0, 1000, 800), 60, 50
    hides = lambda at: [face for face in (*ring, head_, words) if face.intersects(QRectF(at.x(), at.y(), w, h))]
    spot = spaceacts.free_way(ground, w, h, room, None)
    assert spot is not None and not hides(spot)
    wide = spaceacts.Ground(head_, words, [*ring, QRectF(440, 340, 120, 30)], crowd=True, faces=ring)  # words over the head now
    way, at = spaceacts.best_way(wide, w, h, room, None)
    assert way == spaceacts.FREE and not hides(at) and not QRectF(440, 340, 120, 30).intersects(QRectF(at.x(), at.y(), w, h))
    assert spaceacts.best_way(wide, w, h, room, None, spaceacts.FREE, at + QPoint(1, 0)) == (spaceacts.FREE, at + QPoint(1, 0))
    full = [QRectF(400, 300, 200, 60), QRectF(400, 460, 200, 60), QRectF(400, 300, 60, 200), QRectF(540, 300, 60, 200)]
    assert spaceacts.free_way(spaceacts.Ground(head_, words, full, crowd=True, faces=full), w, h, room, None) is None  # past nobody's face


@pytest.mark.parametrize("way, least", [(0, 420), (spaceacts.FREE, 800)])
def test_a_menu_farther_off_waits_longer_for_the_pointer(qapp, way, least):
    pill = NodeActionPill("#d97757")
    pill.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    pill.show()
    pill._way = way
    pill.schedule_hide()
    assert pill._hide_timer.isActive() and pill._hide_timer.interval() == least
    pill.close()


def test_old_talk_draws_a_still_space_no_more(qapp, monkeypatch):
    members, wires = world(), talking()
    space, _ = made(members, wires)
    space.grab()
    still = space.cache
    for later in range(60, 8 * 3600, 60):
        space.clock = lambda later=later: NOW + later
        space.set_members(members, wires)
    assert still is not None and space.cache is still


def test_a_new_talk_lights_no_line(qapp):
    space, clock = made(world())
    space.set_members(world(), talking())
    assert not space.lit_rects(clock[0]) and not space.flying(clock[0])


@pytest.mark.parametrize("ratio", [1.0, 1.25, 1.5])
def test_a_line_between_teams_is_whole_pixels(qapp, ratio):
    space, _ = made(world(), talking())
    picture = QImage(round(1200 * ratio), round(800 * ratio), QImage.Format.Format_RGB32)
    picture.setDevicePixelRatio(ratio)
    picture.fill(0)
    p = QPainter(picture)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath(QPointF(-150.3, 40.7))
    path.lineTo(QPointF(150.2, 40.7))
    space._draw_row(p, path, "#ffffff", "#ffffff", 255, 1)
    p.end()
    row = [y for y in range(picture.height()) if any(picture.pixelColor(x, y).lightness() for x in range(picture.width()))]
    lit = [picture.pixelColor(x, row[0]).lightness() for x in range(picture.width())]
    assert len(row) == round(3 * ratio) and len({v > 0 for v in lit}) == 2
    assert all(v == 0 or v > 150 for v in lit)  # none half there


def test_no_square_of_a_drawn_line_is_on_a_teams_name(qapp, monkeypatch):
    space, _ = made(world(), talking())
    move(space, head(space, "shop/lead"))
    space.grab()
    way = space.thread_between(("docs", "shop")).path()
    spot = way.pointAtPercent(0.5)
    at = space.to_screen(spot.x(), spot.y())
    real = space.name_over
    monkeypatch.setattr(space, "name_over", lambda team, *rest: at if team == "blog" else real(team, *rest))  # right on the line
    monkeypatch.setattr(space, "put", lambda p, runs, spot, seen, real=space.put: real(p, runs, spot, 0.0))  # only its place
    seen = space.layer(space.draw_under, 0.0).toImage()
    name = space.labels["blog"]
    assert name.contains(at + QPointF(0, name.height() / 2))
    inside = {seen.pixelColor(x, y).name() for x in range(math.ceil(name.left()), int(name.right()))
              for y in range(math.ceil(name.top()), int(name.bottom()))}
    monkeypatch.setattr(space, "lines", lambda: (set(), set()))
    bare = space.layer(space.draw_under, 0.0).toImage()
    assert inside == {bare.pixelColor(x, y).name() for x in range(math.ceil(name.left()), int(name.right()))
                      for y in range(math.ceil(name.top()), int(name.bottom()))}
    assert seen != bare  # the line is there, beside it


def test_no_square_is_on_a_teams_name(qapp):
    space, _ = made(world(), talking())
    space.grab()
    name = space.labels["shop"]
    path = QPainterPath(QPointF(*space.to_world(QPointF(name.left() - 60, name.center().y()))))
    path.lineTo(QPointF(*space.to_world(QPointF(name.right() + 60, name.center().y()))))
    picture = QImage(space.size(), QImage.Format.Format_RGB32)
    picture.fill(0)
    p = QPainter(picture)
    space._draw_row(p, path, "#ffffff", "#ffffff", 255, 1)
    p.end()
    lit = [x for x in range(picture.width()) if picture.pixelColor(x, round(name.center().y())).lightness()]
    assert lit and not [x for x in lit if name.left() <= x <= name.right()]
    assert min(lit) < name.left() and max(lit) > name.right()


def test_an_open_talk_keeps_its_line_and_is_clicked_again(qapp):
    space, _ = made(world(), talking())
    pairs = tuple(sorted([ACROSS, G.pair("shop/api", "docs/ui")]))
    space.show_talk_open(pairs)
    assert space.lines() == (set(), set(pairs))
    link = space.space.links[ACROSS]
    spot = space._link_path(link, space.space.nodes[link.a], space.space.nodes[link.b]).pointAtPercent(0.5)
    assert space.talk_at(space.to_screen(spot.x(), spot.y())) == pairs
    space.show_talk_open(())
    assert space.lines() == (set(), set())


# --- the pointer's way from a head to its line --------------------------------------------------------------


@pytest.fixture
def quiet(qapp, monkeypatch):
    monkeypatch.setattr(G, "motion", lambda: "none")
    space, _ = made(world(), talking())
    space.talk_of = lambda pairs: [Said(*pairs[0], teams.Message(T0, "lead", "lead", "Ship it."))] if pairs else []
    space.grab()
    return space


def walk(space, spots, wait=60):
    for a, b in pairwise(spots):
        for i in range(1, 9):
            move(space, a + (b - a) * (i / 8))
            QTest.qWait(wait)


@pytest.mark.parametrize("over", ["shop/lead", "shop", "shop/api"])
def test_slowly_and_with_a_detour_the_line_is_still_there_and_opens(quiet, over):
    space = quiet
    start = space.labels[over].center() if over in space.labels else head(space, over)
    move(space, start)
    k = G.pair("shop/api", "docs/ui")
    way = space.thread_between(("docs", "shop")).path() if over != "shop/api" else space._link_path(
        space.space.links[k], space.space.nodes[k[0]], space.space.nodes[k[1]])
    mid = way.pointAtPercent(0.5)
    goal = space.to_screen(mid.x(), mid.y())
    aside = QPointF(-(goal - start).y(), (goal - start).x())
    aside *= 45.0 / math.hypot(aside.x(), aside.y())
    before = space.lines()
    walk(space, [start, start + (goal - start) * 0.4 + aside, goal])  # about a second: longer than it is held for one at rest
    assert before[0] | before[1] and before[0] <= space.lines()[0] and before[1] <= space.lines()[1]
    assert until(space.note.isVisible) and "Ship it." in space.note.said()
    asked = []
    space.talk_picked.connect(asked.append)
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=goal.toPoint())
    assert asked and k in asked[0]


@pytest.mark.parametrize("off", [0.0, 5.0])
def test_a_long_line_has_the_pointer_all_along(quiet, off):
    space, k, nodes = quiet, ("docs", "shop"), quiet.space.nodes
    leads = {name: (nodes[f"{name}/lead"].x, nodes[f"{name}/lead"].y) for name in k}
    for n in nodes.values():  # the two far from each other, the rest out of the way
        x, y = leads.get(n.team, (0.0, -9000.0))
        n.x, n.y = n.x - x + (480.0 if n.team == "shop" else -480.0), n.y - y
    space.fitting, space.cam, space.aim = False, G.Camera(0.0, 0.0, 1.0), G.Camera(0.0, 0.0, 1.0)
    space.space.rest = lambda: None
    space.bows.clear()
    space.bring_lines("team:shop")
    space.grab()
    way = space.thread_between(k).path()
    long = round(way.length())
    spots = [space.to_screen(at.x(), at.y()) for at in (way.pointAtPercent(i / long) for i in range(long + 1))]
    assert long > 500
    tried = 0
    for one, two in pairwise(spots):  # each pixel of it
        along = two - one
        spot = one + QPointF(-along.y(), along.x()) * (off / math.hypot(along.x(), along.y()))
        if space.node_at(spot) is None and space.team_at(spot) is None:
            move(space, spot)
            assert space.thread_over == k and space.talk_over, spot
            tried += 1
    assert tried > 450


def test_a_line_left_is_gone_a_moment_after(quiet):
    space = quiet
    move(space, head(space, "shop/api"))
    move(space, QPointF(4, 60))
    assert space.lines()[1]  # not at once
    assert until(lambda: not any(space.lines())) and space.brought is None
    move(space, head(space, "shop/api"))
    QApplication.sendEvent(space, QEvent(QEvent.Type.Leave))
    assert not any(space.lines())  # out of the space: at once


def test_a_head_the_pointer_passes_over_takes_the_lines_only_when_it_stays(quiet):
    space = quiet
    move(space, head(space, "shop/lead"))
    first = space.lines()
    move(space, head(space, "shop/ui"))
    assert space.hovered == "shop/ui" and space.lines() == first
    move(space, head(space, "shop/ui") + QPointF(0, 120))
    QTest.qWait(3 * G.PASS_MS)
    assert space.brought == "shop/lead"
    move(space, head(space, "shop/lead"))
    move(space, head(space, "shop/ui"))
    assert until(lambda: space.brought == "shop/ui") and space.lines() == (set(), {MATES, LONE})


def clear_of(space, link, but=()):
    a, b = space.space.nodes[link.a], space.space.nodes[link.b]
    path = space._link_path(link, a, b)
    spots = [path.pointAtPercent(i / 40) for i in range(41)]
    return all(min(math.hypot(s.x() - n.x, s.y() - n.y) for s in spots) > n.radius + 4
               for n in space.space.alive() if n not in (a, b) and n.key not in but)


def test_your_tie_goes_round_a_member_in_its_way(qapp):
    tie = G.pair("shop/lead", G.YOU)
    space, _ = made(team("shop", "api", "ui", "tests"), {tie: Wire("you", 3, NOW, G.YOU)})
    assert clear_of(space, space.space.links[tie])


def test_the_links_between_teams_go_round_the_dots(qapp):
    members = world()
    links = {G.pair(a, b): Wire("cross", 2, NOW, a) for a, b in (
        ("shop/lead", "docs/lead"), ("shop/api", "blog/lead"), ("docs/ui", "blog/api"), ("/s1", "docs/lead"))}
    space, _ = made(members, links)
    assert all(clear_of(space, space.space.links[k]) for k in links)
    again, _ = made(members[::-1], dict(reversed(links.items())))
    assert all(clear_of(again, again.space.links[k]) for k in links)
    space.grab()
    again.grab()
    assert again.bows == space.bows  # the same way whatever order they are told in

    # Put a dot directly on the chord between shop/lead and docs/lead: best_bow must curve clear of it.
    clear, _ = made([*team("shop"), *team("docs"), G.Member("", "login", session="s1", project="web-app")],
                    {ACROSS: Wire("cross", 2, NOW, "shop/lead")})
    a, b, mid = clear.space.nodes["docs/lead"], clear.space.nodes["shop/lead"], clear.space.nodes["/s1"]
    clear.space.nodes[G.YOU].x, clear.space.nodes[G.YOU].y = 0.0, -500.0
    a.x, a.y, b.x, b.y = -150.0, 0.0, 150.0, 0.0
    mid.x, mid.y = 0.0, 0.0
    clear.space.spots = {n.key: (n.x, n.y) for n in clear.space.alive()}
    clear.clear_ways()
    clear.bowed.clear()
    assert clear.thread_of(a, b).bow != 0.0
    assert clear_of(clear, clear.space.links[ACROSS])

    # Put a bystander dot's words (below its dot) on a horizontal 'you' chord: best_bow bends off the words.
    you = clear.space.nodes[G.YOU]
    you.x, you.y = -150.0, 0.0
    a.x, a.y = 0.0, -500.0
    mid.x, mid.y = 0.0, -24.0  # circle clear of y=0, but its words (y in [-24, +20]) sit right on the chord
    clear.space.spots = {n.key: (n.x, n.y) for n in clear.space.alive()}
    clear.clear_ways()
    assert clear.best_bow((you.x, you.y), (b.x, b.y), {you.key, b.key}) != 0.0


def test_a_letter_goes_round_the_words_of_the_team_it_comes_to(qapp):
    """Its way from their end of the thread to the head, beside a teammate's name."""
    space, _ = made(world())
    n, mate = space.space.nodes["docs/lead"], next(m for m in space.space.alive() if m.team == "docs" and not m.lead)
    space.clear_ways()
    space.bowed.clear()
    gate = (mate.x - 34.0, mate.y + 26.0)
    n.x, n.y = mate.x + 150.0, mate.y + 10.0
    space.boxes = {mate.key: ((mate.x, mate.y), mate.dot())}
    way = QPainterPath(QPointF(*gate))
    space._reach(way, n, gate, (gate[0] - 80.0, gate[1] - 4.0), out=True)
    spots = [way.pointAtPercent(i / 40) for i in range(41)]
    word = (mate.x, mate.y + mate.radius + 14.0)  # the middle of its name
    assert min(math.hypot(p.x() - word[0], p.y() - word[1]) for p in spots) > 14.0
    assert (spots[-1].x(), spots[-1].y()) == pytest.approx((n.x, n.y))


def test_two_across_their_lead_talk_round_it_not_through_it(qapp):
    talk = G.pair("shop/api", "shop/ui")
    space, _ = made(team("shop", "api", "ui"), {talk: Wire("bus", 3, NOW, "shop/api")})
    link, lead = space.space.links[talk], space.space.nodes["shop/lead"]
    assert clear_of(space, link)
    for key, x in ((link.a, -150.0), (link.b, 150.0)):  # put either side of it
        space.space.put({key: (lead.x + x, lead.y)})
    space.space.rest()
    space.clear_ways()
    space.bowed.clear()
    a, b = space.space.nodes[link.a], space.space.nodes[link.b]
    assert space._link_path(link, a, b).elementCount() > 2 and clear_of(space, link)


def test_one_tied_by_hand_stays_tied_when_they_talk_too(qapp):
    members = world()
    wires = {ACROSS: Wire("cross", 2, NOW, "shop/lead")}
    space, _ = made(members, wires)
    space.set_related_links([("shop-lead", "docs-lead")])
    assert space.space.links[ACROSS].kind == "rel"
    space.set_members(members, wires)
    assert space.space.links[ACROSS].kind == "rel" and space.space.links[ACROSS].count == 2
    space.set_related_links([])
    space.set_members(members, wires)
    assert space.space.links[ACROSS].kind == "cross"


def test_a_glowing_arc_is_painted_whole(qapp):
    space, clock = made(world(), {ACROSS: Wire("cross", 2, NOW, "shop/lead")})
    link = space.space.links[ACROSS]
    link.lit_at = clock[0]
    a, b = space.space.nodes[link.a], space.space.nodes[link.b]
    a.x, a.y, b.x, b.y = -200.0, 0.0, 200.0, 0.0
    space.bows[ACROSS] = 0.4  # deep arc whose midpoint lies well outside the straight chord's box
    mid = space._link_path(link, a, b).pointAtPercent(0.5)
    assert abs(mid.y()) > 40.0
    assert any(rect.contains(space.to_screen(mid.x(), mid.y()).toPoint()) for rect in space.lit_rects(clock[0]))


def said(sender, receiver, minutes=0, text="hi"):
    return teams.Message(T0 + timedelta(minutes=minutes), sender, receiver, text)


def snapshot(**conversations):
    people = {"shop": ["lead", "api", "ui"], "docs": ["lead", "api", "ui"], "blog": ["lead", "api"]}
    return SimpleNamespace(sessions={}, team_states={
        name: SimpleNamespace(said=conversations.get(name, []), sessions={},
                              team=SimpleNamespace(created="", members=[SimpleNamespace(name=n) for n in names]))
        for name, names in people.items()})


def test_the_wires_say_who_spoke_last_and_when():
    links = {G.pair("shop/api", "shop/lead"): ("bus", 2), G.pair("shop/api", "shop/ui"): ("bus", 1)}
    talks = G.Talks()
    snap = snapshot(shop=[said("lead", "api"), said("api", "lead", 2), said("lead", "api", 1),
                          said("api", "docs-lead", 5)])
    out = talks.wires(snap, world(), links)
    assert out[G.pair("shop/api", "shop/lead")] == Wire("bus", 2, NOW + 120, "shop/api")  # older entry after newer does not overwrite
    assert out[G.pair("shop/api", "shop/ui")] == Wire("bus", 1)  # not known
    assert out[G.pair("shop/api", "docs/lead")] == Wire("cross", 1, NOW + 300, "shop/api")
    snap.team_states["shop"].said.append(said("lead", "all", 9))  # to everyone: the last word to each
    out = talks.wires(snap, world(), links)
    assert out[G.pair("shop/api", "shop/lead")][2:] == (NOW + 540, "shop/lead")


def test_the_same_lists_are_not_read_again(monkeypatch):
    talks, snap, reads = G.Talks(), snapshot(shop=[said("lead", "api")]), []
    real = G.cross_wires
    monkeypatch.setattr(G, "cross_wires", lambda *a: reads.append(1) or real(*a))
    members = world()
    for _ in range(3):
        talks.wires(snap, members, {})
    assert len(reads) == 1
    # Changing the member list (e.g. a new dot opens) invalidates the cross-wire cache.
    talks.wires(snap, [*members, G.Member("", "extra", session="s2", project="web-app")], {})
    assert len(reads) == 2


@pytest.mark.parametrize(("label", "tone", "mark"), [
    ("◐ limit · 16:00", "to-continue", "◐"), ("▲ cut off", "to-continue!", "▲"), ("○ unanswered", "to-continue!", "○"),
    ("× error", "to-continue", "×"), ("at the limit", "to-continue", ""), ("✓ done", "done", ""), ("", "plain", "")])
def test_why_it_stopped_is_the_tables_sign(label, tone, mark):
    assert G.mark_of(label, tone) == mark


def test_a_stopped_one_wears_its_sign_and_no_open_light(qapp, monkeypatch):
    drawn = []
    monkeypatch.setattr(G.signs, "draw", lambda p, sign, *_, **__: drawn.append(sign))
    space, _ = made([G.Member("", "a", state="stopped", session="a"), G.Member("", "b", session="b"),
                     G.Member("", "c", state="stopped", session="c", live=False, mark="▲"),
                     G.Member("", "d", session="d", live=False)])
    drawn.clear()
    space.cache = None
    space.grab()
    assert sorted(drawn) == ["▲", "◐"]


def test_the_panel_tells_the_space_the_links_and_the_mail(qapp, monkeypatch):
    monkeypatch.setattr(G, "members_of", lambda snap, **_: (world(), {}))
    monkeypatch.setattr(G, "waiting_letters", lambda snap, members: {"shop/api": [
        Unread(("lead", str(k), 1.0), "shop/lead", 0.3, 1.0) for k in range(2)]})
    panel = G.TeamsSpace(look.accent())
    snap = snapshot(shop=[said("api", "docs-lead")])
    snap.view = SimpleNamespace(teams=[], sessions=[])
    panel.set(snap)
    link = panel.space.space.links[G.pair("shop/api", "docs/lead")]
    assert (link.kind, link.count, link.last) == ("cross", 1, "shop/api")
    assert panel.space.mail == {"shop/api": 2}
    panel.close()
    panel.deleteLater()


@pytest.mark.parametrize("ratio", [1.0, 1.1, 1.25, 1.5])
def test_your_pixels_side_by_side_meet_on_any_screen(qapp, ratio):
    cells = [spacepixels.Square(40.3 + col * spacepixels.CELL, 30.7 + row * spacepixels.CELL, spacepixels.CELL, False)
             for row in range(3) for col in range(5)]
    picture = QImage(round(120 * ratio), round(80 * ratio), QImage.Format.Format_RGB32)
    picture.setDevicePixelRatio(ratio)
    picture.fill(look.GROUND)
    p = QPainter(picture)
    spacepixels.draw(p, cells, ratio)
    p.end()
    lit = [(x, y) for x in range(picture.width()) for y in range(picture.height())
           if picture.pixelColor(x, y).lightness() > 200]
    across, down = {x for x, _ in lit}, {y for _, y in lit}
    assert len(lit) == len(across) * len(down) == (max(across) - min(across) + 1) * (max(down) - min(down) + 1)


def test_a_hint_with_no_room_for_all_of_it_is_one_less_not_half_of_one(qapp):
    metrics = SimpleNamespace(horizontalAdvance=len)
    said = "click a team: focus it · double click fits"
    assert G.fewer(said, metrics, 60) == said
    assert G.fewer(said, metrics, 30) == "click a team: focus it"
    assert G.fewer(said, metrics, 5) == "click a team: focus it"  # the foot cuts that one


@pytest.mark.parametrize("zoom", [0.65, 0.8, 1.0, 1.3, 1.6])
def test_a_teams_name_is_clear_of_its_leads_bar_at_any_zoom(qapp, zoom):
    space, _ = made([replace(m, context=0.6) for m in team("shop")])  # its name stands right over it
    space.fitting = False
    space.cam.s = space.aim.s = zoom
    space.grab()
    lead = space.space.nodes["shop/lead"]
    bar = faces.bar_box(QPointF(lead.x, lead.y), lead.radius, True)
    top, name = space.to_screen(bar.left(), bar.top()), space.labels["shop"]
    assert name.left() < top.x() + bar.width() * zoom and top.x() < name.right()
    assert name.bottom() - G.HALO <= top.y()


@pytest.mark.parametrize("focus", [None, "shop"])
@pytest.mark.parametrize("size", [(334, 225), (360, 260), (420, 330)])
def test_a_low_panel_keeps_every_word_off_its_foot(qapp, size, focus):
    clock = [100.0]
    space = G.GraphSpace(now=lambda: clock[0])
    space.clock = lambda: NOW
    space.resize(*size)
    space.show()
    QApplication.processEvents()
    space.set_members([*team("shop", "api", "ui", "tests"), G.Member("", "login", session="s1", project="web-app"),
                       G.Member("", "limits", session="s2", project="api")])
    run(space, clock)
    if focus:
        space.focus(focus)
        run(space, clock)
    space.grab()
    nodes = [n for n in space.space.alive() if not focus or n.team == focus]
    spots = [spot for _, _, spot, _ in space.word_spots(clock[0], nodes, set())]
    assert len(spots) >= len(nodes) - 1
    assert max(spot.bottom() for spot in spots) <= space.view_height() + 2 * G.HALO
    assert space.labels["shop"].top() >= 0
