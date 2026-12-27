"""The space's links (desktop/graphspace.py): how much two said (width), how long ago (brightness), who spoke last
(the arrows), the arcs between teams and their way round what stands there, the numbers on hover, and the signs
of why a session stopped. Skipped without the desktop extra."""

import importlib
import math
import os
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication

from tabmancer import teams
from tabmancer.desktop import faces, look, spacepixels
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.spacemessages import Unread, Wire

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


def test_brightness_falls_with_time():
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
    told.clear()
    space.cache = None
    space.grab()
    spoke = [link for link in space.space.links.values() if link.last]
    nodes, onward = space.space.nodes, []
    for link in spoke:  # between two teams: on their one line, by the side that spoke last
        side = nodes[link.last].team or nodes[link.last].key
        onward.append(side == space.pair_of(nodes[link.a], nodes[link.b])[0] if link.kind == "cross" else link.last == link.a)
    assert sorted(told) == sorted(onward) and len(told) == 5  # none where nobody did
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
