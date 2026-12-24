"""Where the teams stand in the space (desktop/spaceformation.py and graphspace's use of it): each team's own
steady shape, no body on another, the same places after a restart, a drag, the homes kept in desktop.json, and
nothing moving for a message or a state. Skipped without the desktop extra."""

import importlib
import math
import os
import random
from dataclasses import replace
from datetime import date, timedelta
from itertools import combinations, pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import frame, look
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import spaceformation as F

look.fonts_for_offscreen()
MADE = "2026-01-05T10:00:00+00:00"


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


def team(name, *mates, lead=True):
    names = (["lead"] if lead else []) + list(mates)
    return [G.Member(name, n, n == "lead", session=f"{name}-{n}", model="sonnet 5.6", project=name) for n in names]


def alone(*titles, project=""):
    return [G.Member("", t, session=f"s-{t}", model="opus 5.6", project=project or t) for t in titles]


def world():
    return [*team("shop", "api", "ui", "tests"), *team("docs-site", "writer", "examples"),
            *team("mobile-app", *(f"part-{i}" for i in range(9))), *team("data-pipeline", "a", "b", "c", lead=False),
            *alone("login", "rate", "tokens"), *alone("one", "two", "three", project="api-server")]


def made(members, links=None, homes=None, rosters=None, pins=None, clock=None):
    clock = clock or [100.0]
    space = G.GraphSpace(now=lambda: clock[0])
    space.set_canvas_mode(True)
    space.resize(1200, 800)
    if pins:
        space.set_pinned_positions(pins)
    if homes:
        space.set_homes(homes)
    space.show()
    QApplication.processEvents()
    space.set_members(members, links, rosters=rosters)
    run(space, clock)
    return space, clock


def run(space, clock, most=2000):
    for _ in range(most):
        if not space.frames.isActive():
            return
        clock[0] += 0.016
        space.on_frame()
    raise AssertionError("still moving")


def where(space):
    return {k: (n.x, n.y) for k, n in space.space.nodes.items()}


def far(one, two):
    return max(math.hypot(one[k][0] - two[k][0], one[k][1] - two[k][1]) for k in one.keys() & two.keys())


def assert_apart(space):
    bodies = list(space.space.bodies.values())
    for a, b in combinations(bodies, 2):
        assert math.hypot(a.x - b.x, a.y - b.y) >= a.r + b.r, (a.key, b.key)
    for body in bodies:
        assert math.hypot(body.x, body.y) >= body.r + 30, f"you stand in {body.key}"
        for n in space.space.alive():
            if n.key not in body.offsets:
                assert math.hypot(n.x - body.x, n.y - body.y) > body.r, (n.key, "inside", body.key)


def test_no_team_stands_on_another_and_no_stranger_inside_one(qapp):
    space, _ = made(world())
    assert len(space.space.bodies) == 8  # four teams, three alone, one project's three together
    assert_apart(space)


def test_the_order_they_are_told_in_changes_nothing(qapp):
    members = world()
    first, _ = made(members)
    for seed in range(4):
        mixed = list(members)
        random.Random(seed).shuffle(mixed)
        again, _ = made(mixed)
        assert far(where(first), where(again)) < 0.01


def test_a_restart_brings_everyone_back_where_they_were(qapp):
    members, told = world(), []
    space, clock = made(members[:1])
    space.homes_changed.connect(told.append)
    for i in range(2, len(members) + 1):  # opened one after another through the day
        space.set_members(members[:i])
        run(space, clock)
    assert_apart(space)
    frame.save_canvas_homes(told[-1])
    back, _ = made(members[::-1], homes=frame.load_canvas_homes())
    assert far(where(space), where(back)) < 0.5
    assert {t: back.tint(t) for t in back.teams()} == {t: space.tint(t) for t in space.teams()}  # its colour too


def test_one_leaving_moves_nobody_and_comes_back_to_its_slot(qapp):
    members = world()
    rosters = {"shop": (MADE, ["lead", "api", "ui", "tests"])}
    space, clock = made(members, rosters=rosters)
    before = where(space)
    space.set_members([m for m in members if m.key != "shop/ui"], rosters=rosters)
    run(space, clock)
    assert "shop/ui" not in space.space.nodes and far(before, where(space)) == 0
    space.set_members(members, rosters=rosters)
    run(space, clock)
    assert far(before, where(space)) < 0.01


def test_a_message_a_state_or_a_new_link_wakes_no_spring(qapp):
    members = world()
    space, clock = made(members)
    before = where(space)
    space.set_members(members, {G.pair("shop/api", "shop/ui"): ("bus", 1)})  # a first message between them
    assert not space.space.running() and not space.full
    members[1] = replace(members[1], state="working")
    space.set_members(members, {G.pair("shop/api", "shop/ui"): ("bus", 2)})
    assert not space.space.running() and not space.full
    space.send("shop/api", "shop/ui")
    for _ in range(30):
        clock[0] += 0.016
        space.on_frame()
        assert not space.space.running() and not space.full
    assert where(space) == before


def test_the_lead_is_in_the_middle_and_the_ring_is_even(qapp):
    space, _ = made(team("shop", "api", "ui", "tests", "docs"))
    lead = space.space.nodes["shop/lead"]
    mates = [n for n in space.space.alive() if n.team == "shop" and not n.lead]
    reach = [math.hypot(n.x - lead.x, n.y - lead.y) for n in mates]
    assert max(reach) - min(reach) < 0.01
    assert all(abs(n.x - lead.x) > 10 for n in mates)  # none straight over or under the lead's words


def test_those_who_talk_most_stand_side_by_side():
    names = ["a", "b", "c", "d", "e", "f"]
    order = F.chain(names, {("c", "d"): 1, ("a", "d"): 9, ("d", "e"): 6, ("b", "f"): 5})
    assert sorted(order) == names
    side_by_side = {frozenset(two) for two in pairwise(order)}
    assert {frozenset("ad"), frozenset("de"), frozenset("bf")} <= side_by_side and frozenset("cd") not in side_by_side
    assert F.chain(names, {}) == names


def test_a_big_team_takes_a_second_ring():
    assert {ring for ring, _ in F.ring_slots(10)} == {0}
    assert [ring for ring, _ in F.ring_slots(12)] == [0] * 8 + [1] * 4


def test_a_team_without_a_lead_is_a_ring_alone_and_a_lead_alone_stands_in_its_middle(qapp):
    space, _ = made([*team("peers", "a", "b", "c", "d", lead=False), *team("two", "a", "b", lead=False), *team("solo")])
    body = space.space.bodies["team:peers"]
    mates = [n for n in space.space.alive() if n.team == "peers"]
    cx, cy = sum(n.x for n in mates) / 4, sum(n.y for n in mates) / 4
    reach = [math.hypot(n.x - cx, n.y - cy) for n in mates]
    assert max(reach) - min(reach) < 0.01 and min(reach) > 30 and len(body.offsets) == 4
    solo, node = space.space.bodies["team:solo"], space.space.nodes["solo/lead"]
    assert math.hypot(node.x - solo.x, node.y - solo.y) < 20 and solo.r >= F.BODY_LEAST
    assert_apart(space)


def dots(name, *mates, lead=True):
    return [F.Dot(f"{name}/{n}", n, name, lead=lead and n == "lead") for n in (["lead"] if lead else []) + list(mates)]


def test_one_taken_off_a_team_gives_up_its_slot_and_a_new_one_moves_nobody():
    homes = {}
    names = ["lead", "a", "b", "c", "d", "e"]
    whole = F.plan(dots("shop", *names[1:]), homes, rosters={"shop": (MADE, names)})["team:shop"]
    few = F.plan(dots("shop", "a"), homes, rosters={"shop": (MADE, names)})["team:shop"]
    assert homes["team:shop"].order == names[1:] and few.r < whole.r  # most away: their slots kept, the ring drawn in
    F.plan(dots("shop", "a", "b", "d", "e"), homes, rosters={"shop": (MADE, ["lead", "a", "b", "d", "e"])})
    assert homes["team:shop"].order == ["a", "b", "d", "e"]
    F.plan(dots("shop", "a", "b", "d", "e", "new"), homes, rosters={"shop": (MADE, ["lead", "a", "b", "new", "d", "e"])})
    assert homes["team:shop"].order == ["a", "b", "d", "e", "new"]


def test_a_new_team_lands_beside_the_one_it_talks_to():
    def gap(bodies, one, two):
        a, b = bodies[f"team:{one}"], bodies[f"team:{two}"]
        return math.hypot(a.x - b.x, a.y - b.y) - a.r - b.r

    old = [d for name in ("a", "b", "c", "d") for d in dots(name, "x", "y", "z")]
    homes = {}
    F.plan(old, homes)
    for friend in ("a", "b", "c", "d"):
        bodies = F.plan([*old, *dots("new", "x")], {k: F.Home(h.x, h.y, list(h.order)) for k, h in homes.items()},
                        talks={(f"{friend}/x", "new/x"): 20})
        assert gap(bodies, friend, "new") < 60 < max(gap(bodies, other, "new") for other in "abcd")


def test_the_open_ones_stand_nearer_than_the_closed():
    lone = [F.Dot(f"/{n}", n, live=n in "xy") for n in "pqrstuvwxy"]
    away = {b.key[-1]: math.hypot(b.x, b.y) for b in F.plan(lone, {}).values()}
    assert max(away["x"], away["y"]) <= min(away[n] for n in "pqrstuvw") < max(away.values())


def test_the_teams_balance_round_you():
    bodies = F.plan([d for name in "abcd" for d in dots(name, "x", "y", "z")], {}).values()
    middle = math.hypot(sum(b.x for b in bodies), sum(b.y for b in bodies)) / 4
    assert middle < 0.15 * max(math.hypot(b.x, b.y) for b in bodies)


def test_a_projects_sessions_stand_together_or_each_alone(qapp):
    members = alone(*(f"session {i}" for i in range(7)), project="api-server")
    space, clock = made(members)
    assert list(space.space.bodies) == ["project:api-server"]
    boxes = [(n.x - n.half, n.x + n.half, n.y - n.radius, n.y - n.radius + n.below) for n in space.space.alive() if n.key != G.YOU]
    assert not any(a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3] for a, b in combinations(boxes, 2))
    space.set_cluster_projects(False)
    run(space, clock)
    assert len(space.space.bodies) == 7 and all(k.startswith("lone:") for k in space.space.bodies)
    assert_apart(space)


def test_a_team_dragged_past_another_leaves_it_where_it_was(qapp):
    space, clock = made([*team("shop", "api", "ui"), *team("docs", "api", "ui"), *team("blog", "api", "ui")])
    before = where(space)
    shop, docs = space.space.bodies["team:shop"], space.space.bodies["team:docs"]
    start = space.to_screen(*before["shop/lead"])
    over, far_off = QPointF(docs.x - shop.x, docs.y - shop.y) * space.cam.s, QPointF(0, 1500)
    mouse(space, QEvent.Type.MouseButtonPress, start)
    mouse(space, QEvent.Type.MouseMove, start + over)
    space.on_frame()
    pushed = space.space.bodies["team:docs"]
    assert math.hypot(pushed.x - docs.x, pushed.y - docs.y) > 20  # it makes way
    mouse(space, QEvent.Type.MouseMove, start + far_off)
    mouse(space, QEvent.Type.MouseButtonRelease, start + far_off)
    run(space, clock)
    after = where(space)
    assert all(math.hypot(after[k][0] - before[k][0], after[k][1] - before[k][1]) < 0.5 for k in before if k.startswith("docs/"))


def test_only_a_pinned_lead_holds_its_whole_team(qapp):
    members = team("shop", "api", "ui")
    space, _ = made(members, pins={"shop-lead": (300.0, -200.0)})
    assert space.space.bodies["team:shop"].fixed and where(space)["shop/lead"] == (300.0, -200.0)
    space, _ = made(members, pins={"shop-api": (300.0, -200.0)})
    assert not space.space.bodies["team:shop"].fixed and where(space)["shop/api"] == (300.0, -200.0)
    assert abs(space.space.nodes["shop/lead"].x) < 290


def test_a_team_back_again_does_not_share_a_colour(qapp):
    shop, docs = team("shop", "api"), team("docs", "api")
    space, clock = made(shop)
    space.set_members(docs)  # shop closed: its colour is free, docs takes it
    run(space, clock)
    space.set_members([*shop, *docs])
    assert space.tint("shop") != space.tint("docs")


def test_a_new_team_of_an_old_name_starts_fresh(qapp):
    old = {"team:shop": {"x": 900.0, "y": 0.0, "order": ["ui", "api"], "made": MADE, "seen": date.today().isoformat()}}
    names = ["lead", "api", "ui"]
    same, _ = made(team("shop", "api", "ui"), homes=old, rosters={"shop": (MADE, names)})
    assert same.space.bodies["team:shop"].x == pytest.approx(900)
    new, _ = made(team("shop", "api", "ui"), homes=old, rosters={"shop": ("2026-02-01T09:00:00+00:00", names)})
    assert abs(new.space.bodies["team:shop"].x) < 400
    assert new.canvas_homes["team:shop"].order == ["api", "ui"]


def test_homes_long_empty_are_let_go_and_broken_ones_left_out():
    today = date.today()
    home = {"x": 1.0, "y": 2.0, "order": ["a"], "made": "", "tint": "", "seen": today.isoformat()}
    long_gone = {**home, "seen": (today - timedelta(days=frame.HOMES_DAYS + 1)).isoformat()}
    frame.save_canvas_pins({"kept": (1.0, 2.0)})
    frame.save_canvas_homes({"team:shop": home, "team:old": long_gone, **{f"lone:{i}": home for i in range(400)}})
    kept = frame.load_canvas_homes()
    assert "team:old" not in kept and len(kept) == frame.HOMES_MOST
    assert frame.load_canvas_pins() == {"kept": (1.0, 2.0)}  # the rest of the file as it was
    frame.merge_json(frame.LAYOUT_FILE, canvas_homes={"team:a": {"x": "far"}, "team:b": 3, "team:c": home,
                                                      "team:d": {**home, "x": float("nan")}})
    assert frame.load_canvas_homes() == {"team:c": home}


def mouse(space, kind, point):
    button = Qt.MouseButton.LeftButton
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    event = QMouseEvent(kind, point, point, button, held, Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseButtonPress: space.mousePressEvent, QEvent.Type.MouseMove: space.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: space.mouseReleaseEvent}[kind](event)


def drag(space, clock, start, by, steps=8):
    mouse(space, QEvent.Type.MouseButtonPress, start)
    for i in range(1, steps + 1):
        mouse(space, QEvent.Type.MouseMove, start + by * (i / steps))
        clock[0] += 0.016
        space.on_frame()
    mouse(space, QEvent.Type.MouseButtonRelease, start + by)
    run(space, clock)


@pytest.mark.parametrize("by_name", [False, True])
def test_the_lead_or_the_name_takes_the_whole_team_along(qapp, by_name):
    space, clock = made(world())
    told = []
    space.homes_changed.connect(told.append)
    space.grab()
    lead, api = space.space.nodes["shop/lead"], space.space.nodes["shop/api"]
    gap = (api.x - lead.x, api.y - lead.y)
    was = (lead.x, lead.y)
    start = space.labels["shop"].center() if by_name else space.to_screen(lead.x, lead.y)
    drag(space, clock, start, QPointF(60, -400))
    assert lead.x - was[0] == pytest.approx(60 / space.cam.s, abs=8) and lead.y < was[1] - 200
    assert (api.x - lead.x, api.y - lead.y) == pytest.approx(gap, abs=0.01)  # its shape as it was
    assert_apart(space)
    assert told and told[-1]["team:shop"]["y"] == pytest.approx(space.space.bodies["team:shop"].y, abs=0.1)
    assert space.chosen is None  # a drag is no click


def test_a_click_on_a_teams_name_still_picks_it(qapp):
    space, clock = made(world())
    space.grab()
    picked, before = [], where(space)
    space.team_picked.connect(picked.append)
    spot = space.labels["shop"].center()
    mouse(space, QEvent.Type.MouseButtonPress, spot)
    mouse(space, QEvent.Type.MouseMove, spot + QPointF(1, 1))
    mouse(space, QEvent.Type.MouseButtonRelease, spot + QPointF(1, 1))
    run(space, clock)
    assert picked == ["shop"] and space.focused == "shop" and space.carrying is None
    assert where(space) == before


def test_a_member_dragged_springs_back_and_a_lone_session_stays_where_it_is_put(qapp):
    space, clock = made(world())
    before = where(space)
    api = space.space.nodes["shop/api"]
    drag(space, clock, space.to_screen(api.x, api.y), QPointF(40, 30))
    assert far(before, where(space)) < 0.01
    lone = space.space.nodes["/s-login"]
    start = space.to_screen(lone.x, lone.y)
    away = max(math.hypot(b.x, b.y) + b.r for b in space.space.bodies.values()) + 200
    end = space.to_screen(0, away)
    drag(space, clock, start, end - start)
    assert (lone.x, lone.y) == pytest.approx((0, away), abs=1.0)


def test_a_lone_session_dropped_on_a_teams_ground_joins_it(qapp):
    space, clock = made(world())
    merged = []
    space.drop_merge.connect(lambda src, into, sid, _at: merged.append((src, into)))
    body, lone = space.space.bodies["team:shop"], space.space.nodes["/s-login"]
    start = space.to_screen(lone.x, lone.y)
    inside = space.to_screen(body.x, body.y + body.r - 12)  # its ground, near no dot
    drag(space, clock, start, inside - start)
    assert merged == [("s-login", "shop")]


def test_one_pinned_by_hand_stays_put_and_the_rest_make_way(qapp):
    members = world()
    free, _ = made(members)
    body = free.space.bodies["team:shop"]
    pins = {"s-login": (body.x, body.y)}  # right where the shop would stand
    space, _ = made(members, pins=pins, homes=free.homes_told)
    assert where(space)["/s-login"] == pins["s-login"]
    assert_apart(space)


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_calm_and_no_motion_go_to_the_rest_at_once(qapp, mode):
    space, _ = made(world()[:4])
    space.set_motion(mode)
    space.set_members(world())
    assert not space.space.running() and not space.frames.isActive()
    for n in space.space.alive():
        if n.key != G.YOU:
            assert (n.x, n.y) == pytest.approx(space.space.place_of(n.key))


def test_a_slider_there_and_back_leaves_the_places_as_they_were(qapp):
    space, clock = made(world())
    before, tuning = where(space), space.space.tuning
    for repel in (2.0, 3.0, 0.2):
        space.tune(replace(tuning, repel=repel))
        run(space, clock)
        assert_apart(space)
    space.tune(tuning)
    run(space, clock)
    assert far(before, where(space)) < 0.01
