"""Where everyone stands in the space (desktop/spaceformation.py and graphspace's use of it): where you put it, it
stays; nobody on another, the same places after a restart, only the one under what you put down going aside, and
nothing moving for a message, a state or a newcomer. Skipped without the desktop extra."""

import importlib
import math
import os
import random
from dataclasses import replace
from datetime import date, timedelta
from itertools import combinations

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
    dots = {n.key: n.dot() for n in space.space.alive()}
    at = where(space)
    for a, b in combinations(sorted(dots), 2):
        into = F.overlap(at[a], dots[a], at[b], dots[b], 0.0)
        assert into is None or min(into) < F.SLACK, (a, b, into)


def test_nobody_stands_on_another_and_no_leads_line_runs_through_a_mate(qapp):
    space, _ = made(world())
    assert_apart(space)
    dots, at = {n.key: n.dot() for n in space.space.alive()}, where(space)
    for a in (d for d in dots.values() if d.lead):
        mates = [d for d in dots.values() if d.team == a.team and d is not a]
        for b, c in ((b, c) for b in mates for c in mates if b is not c):
            assert not F.through(*at[a.key], *at[b.key], at[c.key], c), (b.key, "through", c.key)


def test_a_team_is_no_ring_and_no_row(qapp):
    space, _ = made(team("shop", *(f"part-{i}" for i in range(8))))
    lead = space.space.nodes["shop/lead"]
    mates = [n for n in space.space.alive() if n.team == "shop" and not n.lead]
    reach = sorted(math.hypot(n.x - lead.x, n.y - lead.y) for n in mates)
    assert reach[-1] > 1.4 * reach[0]  # some near, some far
    assert len({round(n.y / 20) for n in mates}) > 4 and len({round(n.x / 20) for n in mates}) > 4


def test_the_teams_fill_the_ground_and_a_few_alone_do_not_take_a_corner_each(qapp):
    space, _ = made(world())
    xs, ys = zip(*where(space).values(), strict=True)
    wide, tall = space.open_ground()
    assert max(xs) - min(xs) > 0.7 * wide and max(ys) - min(ys) > 0.6 * tall
    few, _ = made(alone("a", "b", "c"))
    xs, ys = zip(*where(few).values(), strict=True)
    assert max(xs) - min(xs) < 0.8 * few.open_ground()[0] and few.cam.s > 1.0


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
    frame.save_canvas_homes(told[-1])
    back, _ = made(members[::-1], homes=frame.load_canvas_homes())
    assert far(where(space), where(back)) < 0.5
    assert {t: back.tint(t) for t in back.teams()} == {t: space.tint(t) for t in space.teams()}  # its colour too


def test_one_leaving_moves_nobody_and_comes_back_to_its_place(qapp):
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


def dots(name, *mates, lead=True):
    return [F.Dot(f"{name}/{n}", n, name, lead=lead and n == "lead") for n in (["lead"] if lead else []) + list(mates)]


def test_a_newcomer_moves_nobody_and_stands_near_its_own(qapp):
    space, clock = made(world())
    before = where(space)
    space.set_members([*world(), *team("shop", "new")[1:], *alone("four", project="api-server"), *team("late", "x", "y")])
    run(space, clock)
    after = where(space)
    assert far(before, after) == 0
    assert_apart(space)
    lead, new = after["shop/lead"], after["shop/new"]
    assert math.dist(lead, new) < 330
    near = min(after, key=lambda k: math.dist(after[k], after["/s-four"]) if k != "/s-four" else math.inf)
    assert min(math.dist(after["/s-four"], after[f"/s-{n}"]) for n in ("one", "two", "three")) < 260, near


def test_a_member_away_keeps_its_place_open_for_it():
    homes = {}
    whole = dots("shop", "a", "b", "c", "d")
    at = F.plan(whole, homes, {})
    few = [d for d in whole if d.name != "c"]
    left = F.plan(few, homes, {d.key: at[d.key] for d in few})
    more = F.plan([*few, *dots("shop", "new", lead=False)], homes, left)
    assert math.dist(more["shop/new"], at["shop/c"]) > 40
    assert F.plan(whole, homes, {})["shop/c"] == pytest.approx(at["shop/c"])


def test_those_who_talk_across_stand_nearer(qapp):
    many = [d for name in ("a", "b", "c", "d", "e") for d in dots(name, "x", "y", "z")]
    near = {}
    for friend in ("b", "c", "d", "e"):
        at = F.plan(many, {}, {}, talks={("a/x", f"{friend}/x"): 20})
        gaps = {other: math.dist(at["a/lead"], at[f"{other}/lead"]) for other in "bcde"}
        near[friend] = sorted(gaps, key=gaps.get).index(friend)
    assert sum(near.values()) <= 4 and max(near.values()) <= 2, near  # by chance: 6


def test_a_team_without_a_lead_and_a_lead_alone_have_places_too(qapp):
    space, _ = made([*team("peers", "a", "b", "c", "d", lead=False), *team("solo")])
    assert_apart(space)
    mates = [n for n in space.space.alive() if n.team == "peers"]
    assert max(math.hypot(a.x - b.x, a.y - b.y) for a, b in combinations(mates, 2)) < 600


def test_a_team_back_again_does_not_share_a_colour(qapp):
    shop, docs = team("shop", "api"), team("docs", "api")
    space, clock = made(shop)
    space.set_members(docs)  # shop closed: its colour is free, docs takes it
    run(space, clock)
    space.set_members([*shop, *docs])
    assert space.tint("shop") != space.tint("docs")


def test_a_new_team_of_an_old_name_starts_fresh(qapp):
    seen = date.today().isoformat()
    old = {"team:shop": {"x": 0.0, "y": 0.0, "order": [], "made": MADE, "seen": seen},
           **{f"spot:shop/{n}": {"x": 900.0 + 120 * i, "y": 10.0, "order": [], "made": "", "seen": seen}
              for i, n in enumerate(("lead", "api", "ui"))}}
    names = ["lead", "api", "ui"]
    same, _ = made(team("shop", "api", "ui"), homes=old, rosters={"shop": (MADE, names)})
    assert where(same)["shop/api"] == pytest.approx((1020, 10))
    new, _ = made(team("shop", "api", "ui"), homes=old, rosters={"shop": ("2026-02-01T09:00:00+00:00", names)})
    assert abs(where(new)["shop/api"][0]) < 500 and new.canvas_homes["spot:shop/api"].x < 500


def test_the_homes_of_the_rings_before_are_no_places_now(qapp):
    """desktop.json as an earlier version left it: read, and everyone is given a place."""
    seen = date.today().isoformat()
    old = {key: {"x": 700.0, "y": 500.0, "order": ["api"], "made": MADE, "tint": "", "seen": seen}
           for key in ("team:shop", "lone:s-a", "project:api-server")}
    space, _ = made([*team("shop", "api"), *alone("a")], homes=old)
    assert_apart(space)
    assert len({(round(x), round(y)) for x, y in where(space).values()}) == 4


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


def mouse(space, kind, point, keys=Qt.KeyboardModifier.NoModifier):
    button = Qt.MouseButton.LeftButton
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    event = QMouseEvent(kind, point, point, button, held, keys)
    {QEvent.Type.MouseButtonPress: space.mousePressEvent, QEvent.Type.MouseMove: space.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: space.mouseReleaseEvent}[kind](event)


def drag(space, clock, start, by, steps=8, keys=Qt.KeyboardModifier.NoModifier):
    mouse(space, QEvent.Type.MouseButtonPress, start, keys)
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
    before = where(space)
    lead = space.space.nodes["shop/lead"]
    start = space.labels["shop"].center() if by_name else space.to_screen(lead.x, lead.y)
    drag(space, clock, start, QPointF(60, -900))
    after = where(space)
    for key in (k for k in before if k.startswith("shop/")):  # its shape as it was, all of it as far
        assert (after[key][0] - before[key][0], after[key][1] - before[key][1]) == pytest.approx(
            (60 / space.cam.s, -900 / space.cam.s), abs=0.5), key
    assert all(after[k] == before[k] for k in before if not k.startswith("shop/"))
    assert told and told[-1]["spot:shop/lead"]["y"] == pytest.approx(lead.y, abs=0.1)
    assert space.chosen is None  # a drag is no click


def test_alt_takes_the_lead_alone(qapp):
    space, clock = made(world())
    before, lead = where(space), space.space.nodes["shop/lead"]
    drag(space, clock, space.to_screen(lead.x, lead.y), QPointF(0, -900), keys=Qt.KeyboardModifier.AltModifier)
    after = where(space)
    assert after["shop/lead"][1] < before["shop/lead"][1] - 500
    assert all(after[k] == before[k] for k in before if k != "shop/lead")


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


@pytest.mark.parametrize("key", ["shop/api", "/s-login", G.YOU])
def test_whoever_you_put_somewhere_stays_there_also_after_a_restart(qapp, key):
    space, clock = made(world())
    told = []
    space.homes_changed.connect(told.append)
    before, n = where(space), space.space.nodes[key]
    drag(space, clock, space.to_screen(n.x, n.y), QPointF(30, 900))
    put = (before[key][0] + 30 / space.cam.s, before[key][1] + 900 / space.cam.s)
    assert (n.x, n.y) == pytest.approx(put, abs=0.5)
    assert all(where(space)[k] == before[k] for k in before if k != key)  # nobody else stirs
    frame.save_canvas_homes(told[-1])
    back, _ = made(world(), homes=frame.load_canvas_homes())
    assert where(back)[key] == pytest.approx(put, abs=0.5) and far(where(space), where(back)) < 0.5


def test_put_down_on_another_only_that_one_goes_aside_and_no_farther_than_it_must(qapp):
    space, clock = made(world())
    before, shop, docs = where(space), space.space.nodes["shop/api"], space.space.nodes["docs-site/writer"]
    start, end = space.to_screen(shop.x, shop.y), space.to_screen(docs.x + 6, docs.y + 4)
    drag(space, clock, start, end - start)
    after = where(space)
    assert after["shop/api"] == pytest.approx((before["docs-site/writer"][0] + 6, before["docs-site/writer"][1] + 4), abs=0.5)
    assert_apart(space)
    moved = {k for k in before if k != "shop/api" and math.dist(before[k], after[k]) > 0.5}
    assert "docs-site/writer" in moved and len(moved) <= 2  # only who was under it
    assert math.dist(before["docs-site/writer"], after["docs-site/writer"]) < 130


def test_a_drag_past_others_leaves_them_where_they_were(qapp):
    space, clock = made(world())
    before, shop, docs = where(space), space.space.nodes["shop/lead"], space.space.nodes["docs-site/lead"]
    start = space.to_screen(shop.x, shop.y)
    mouse(space, QEvent.Type.MouseButtonPress, start)
    mouse(space, QEvent.Type.MouseMove, space.to_screen(docs.x, docs.y))
    for _ in range(20):
        clock[0] += 0.016
        space.on_frame()
    assert all(where(space)[k] == before[k] for k in before if not k.startswith("shop/"))
    mouse(space, QEvent.Type.MouseMove, start + QPointF(0, -1500))
    mouse(space, QEvent.Type.MouseButtonRelease, start + QPointF(0, -1500))
    run(space, clock)
    assert all(where(space)[k] == before[k] for k in before if not k.startswith("shop/"))


def test_a_lone_session_dropped_on_a_member_joins_its_team(qapp):
    space, clock = made(world())
    merged = []
    space.drop_merge.connect(lambda src, into, sid, _at: merged.append((src, into)))
    mate, lone = space.space.nodes["shop/ui"], space.space.nodes["/s-login"]
    before, start = where(space), space.to_screen(lone.x, lone.y)
    drag(space, clock, start, space.to_screen(mate.x + 8, mate.y + 6) - start)
    assert merged == [("s-login", "shop")]
    assert far(before, where(space)) < 0.5  # home again till you say yes


def test_one_pinned_by_hand_stays_put_and_the_one_it_lands_on_makes_way(qapp):
    members = world()
    free, _ = made(members)
    spot = where(free)["shop/ui"]
    space, _ = made(members, pins={"s-login": spot}, homes=free.homes_told)
    assert where(space)["/s-login"] == spot
    assert_apart(space)


def test_tidy_up_places_everyone_afresh_and_can_be_undone(qapp):
    space, clock = made(world(), pins={"s-login": (900.0, 700.0)})
    api = space.space.nodes["shop/api"]
    drag(space, clock, space.to_screen(api.x, api.y), QPointF(0, 1500))
    before, told = where(space), []
    space.moved_by_hand.connect(lambda *what: told.append(what))
    space.arrange_again()
    run(space, clock)
    after = where(space)
    assert math.dist(before["shop/api"], after["shop/api"]) > 200 and after["/s-login"] == (900.0, 700.0)
    assert_apart(space)
    ((_, homes, pins),) = told
    space.put_back(homes, pins)
    run(space, clock)
    assert far(before, where(space)) < 0.5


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
    space.tune(tuning)
    run(space, clock)
    assert far(before, where(space)) < 0.01


# --- a team put into a shape ---------------------------------------------------------------------------------


@pytest.mark.parametrize("shape", F.SHAPES)
@pytest.mark.parametrize("count", range(2, 15))
def test_a_shape_has_nobody_on_another_and_keeps_off_the_others(shape, count):
    every = {d.key: d for d in [*dots("shop", *(f"m{i}" for i in range(count - 1))), *dots("docs", "a", "b")]}
    at = F.lay_out(list(every.values()), {}, (1200.0, 800.0))
    new = F.in_shape(shape, "shop", at, every)
    assert set(new) == {k for k in every if every[k].team == "shop"}
    now = at | new
    assert not [(a, b) for a, b in combinations(now, 2) if F.overlap(now[a], every[a], now[b], every[b], 0.0)]


def shop_of(space):
    return {k: at for k, at in where(space).items() if k.startswith("shop/")}


def test_a_shape_moves_only_its_team_and_the_way_back_is_to_before_the_first(qapp):
    space, clock = made(world())
    before, steps = where(space), []
    space.moved_by_hand.connect(lambda words, homes, pins: steps.append((words, homes, pins)))
    assert not space.can_unshape("shop")
    assert space.shape("ring", "shop") and space.shape("fan", "shop")
    run(space, clock)
    after = where(space)
    assert far(after, before) > 10 and all(after[k] == before[k] for k in after if not k.startswith("shop/"))
    assert [words for words, _, _ in steps] == ["the new shape of shop"] * 2
    assert space.unshape("shop") and not space.can_unshape("shop")
    run(space, clock)
    assert far(where(space), before) < 0.01
    space.put_back(*steps[-1][1:])  # Ctrl+Z after it: the fan again
    run(space, clock)
    assert far(where(space), after) < 0.01


def test_a_shape_holds_nobody(qapp):
    """After it all is as after a drag: one is dragged alone, a newcomer finds its own place, a restart keeps it."""
    space, clock = made(world())
    space.shape("grid", "shop")
    run(space, clock)
    after, n, lead = where(space), space.space.nodes["shop/api"], space.space.nodes["shop/lead"]
    out = QPointF(n.x - lead.x, n.y - lead.y)
    drag(space, clock, space.to_screen(n.x, n.y), out * (60 / math.hypot(out.x(), out.y())))  # onto open ground
    now = where(space)
    assert now["shop/api"] != after["shop/api"]
    assert all(now[k] == after[k] for k in ("shop/lead", "shop/ui", "shop/tests"))
    space.set_members([*world(), *team("shop", "docs")[1:]])
    run(space, clock)
    assert far(where(space), now) < 0.01 and "shop/docs" in where(space)
    assert far(where(made([*world(), *team("shop", "docs")[1:]], homes=space.homes_told)[0]), where(space)) < 0.2


def test_one_pinned_stays_out_of_the_shape_and_a_pinned_lead_has_it_round_it(qapp):
    for who in ("lead", "api"):
        space, clock = made(world())
        space.pin_session(f"shop-{who}")
        before = shop_of(space)
        assert space.shape("ring", "shop")
        run(space, clock)
        after = shop_of(space)
        assert far({f"shop/{who}": after[f"shop/{who}"]}, before) < 0.1 and far(after, before) > 10
        assert_apart(space)


@pytest.mark.parametrize("shape", F.SHAPES)
def test_all_teams_each_in_its_shape_apart_and_the_lone_ones_where_they_were(qapp, shape):
    space, clock = made(world())
    before = where(space)
    assert space.shape(shape)
    run(space, clock)
    after = where(space)
    assert_apart(space)
    assert all(after[k] == before[k] for k in after if not space.space.nodes[k].team)
    assert space.can_unshape() and space.unshape()
    run(space, clock)
    assert far(where(space), before) < 0.01


def test_they_set_out_one_after_another_and_are_soon_there(qapp):
    space, clock = made(world())
    before = where(space)
    space.shape("tree", "mobile-app")
    clock[0] += 0.016
    space.on_frame()
    assert 0 < sum(1 for k, at in where(space).items() if math.dist(at, before[k]) > 0.01) < 10
    for _ in range(45):
        clock[0] += 0.016
        space.on_frame()
    assert far(where(space), space.space.spots) < 3.0
    run(space, clock)
    assert not space.space.waits


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_calm_and_no_motion_stand_in_the_shape_at_once(qapp, monkeypatch, mode):
    space, _ = made(world())
    monkeypatch.setattr(G, "motion", lambda: mode)
    space.set_motion(mode)
    assert space.shape("ring", "shop")
    assert far(where(space), space.space.spots) < 1e-9 and not space.space.running()


def test_a_team_of_one_has_no_shape(qapp):
    space, _ = made([*team("shop"), *alone("login")])
    assert not space.can_shape("shop") and not space.can_shape() and not space.shape("ring", "shop") and not space.unshape()


@pytest.mark.parametrize("shape", F.SHAPES)
def test_the_lines_bow_for_where_the_heads_will_stand_not_for_where_they_set_out(qapp, shape):
    ends = ("shop/api", "docs-site/writer", "mobile-app/part-3", "data-pipeline/a")
    space, clock = made(world(), {G.pair(a, b): ("cross", 4) for a, b in combinations(ends, 2)})
    space.shape(shape)
    clock[0] += 0.016
    space.on_frame()
    space.grab()  # on their way: the lines' ways are chosen now
    chosen = {k: bow for k, bow in space.bows.items() if k in space.space.links}
    while space.frames.isActive():
        clock[0] += 0.016
        space.on_frame()
        space.grab()
    settled, drawn = dict(space.bows), dict(space.bowed)
    space.clear_ways()
    space.cache = None
    space.grab()
    assert chosen.items() <= space.bows.items()
    assert settled == space.bows and drawn == pytest.approx(settled)  # the lines between teams too


# --- the teams' names ----------------------------------------------------------------------------------------------


def on_the_names(space):
    """Which heads stand on a team's name as it is drawn."""
    space.grab()
    out = set()
    for box in (box.adjusted(G.HALO, G.HALO, -G.HALO, -G.HALO) for box in space.labels.values()):
        for n in space.space.alive():
            at, r = space.to_screen(n.x, n.y), n.radius * space.cam.s
            if box.adjusted(-r, -r, r, r).contains(at):
                out.add(n.key)
    return out


def test_a_lone_head_on_a_teams_name_goes_to_the_nearest_place_off_it_and_nobody_else_moves():
    dots = {d.key: d for d in [F.Dot("shop/lead", "lead", "shop", lead=True), F.Dot("shop/api", "api", "shop"),
                               F.Dot("/on", "on"), F.Dot("/off", "off"), F.Dot("/pin", "pin", pinned=(60.0, -30.0))]}
    at = {"shop/lead": (0.0, 0.0), "shop/api": (100.0, 0.0), "/on": (-30.0, -55.0), "/off": (0.0, 300.0), "/pin": (60.0, -30.0)}
    moved = F.off_names(at, dots, at)
    assert set(moved) == {"/on"} and math.dist(moved["/on"], at["/on"]) < 160
    names, boxes = F.names_over(at, dots)
    assert F.overlap(moved["/on"], dots["/on"], names["name:shop"], boxes["name:shop"]) is None
    assert not any(F.overlap(moved["/on"], dots["/on"], spot, dots[k]) for k, spot in at.items() if k != "/on")


@pytest.mark.parametrize("size", [(1130, 610), (1660, 920)])
def test_nobody_laid_out_stands_on_a_teams_name(size):
    for few in (3, 6, 9):
        clock = [100.0]
        space = G.GraphSpace(now=lambda clock=clock: clock[0])
        space.set_canvas_mode(True)
        space.set_motion("still")
        space.resize(*size)
        space.show()
        space.set_members([*team("shop", "api", "ui", "tests"), *team("space-overhaul", "a", "b", "c", "d"), *team("docs", "site"),
                           *alone(*(f"a longer name {i}" for i in range(few)))])
        space.fit()
        clock[0] += 3
        assert not on_the_names(space)


def test_a_head_put_where_a_name_was_stays_and_the_name_goes_elsewhere():
    space = made([*team("shop", "api", "ui"), *alone("login")])[0]
    space.set_motion("still")
    space.grab()
    box = space.labels["shop"]
    spot = space.to_world(box.center())
    space.space.put({"/s-login": spot})
    space.changed()
    space.clear_ways()
    node = space.space.nodes["/s-login"]
    node.x, node.y = spot
    assert space.space.place_of("/s-login") == pytest.approx(spot)
    assert "/s-login" not in on_the_names(space) and space.labels["shop"] != box


@pytest.mark.parametrize("size", [(1130, 610), (1660, 920), (560, 700)])
def test_a_teams_name_is_never_far_from_its_team_wherever_it_goes(size):
    for seed in range(8):
        rng, clock = random.Random(seed), [100.0]
        space = G.GraphSpace(now=lambda clock=clock: clock[0])
        space.set_canvas_mode(True)
        space.set_motion("still")
        space.resize(*size)
        space.show()
        space.set_members([*team("shop", *"abcd"[:rng.randint(1, 4)]), *team("space-overhaul", *"abcde"[:rng.randint(1, 5)]),
                           *alone(*(f"a longer name {i}" for i in range(rng.randint(3, 10))))])
        space.fit()
        clock[0] += 3
        space.grab()
        for name, box in space.labels.items():
            off = []
            for n in space.space.alive():
                if n.team == name:
                    at = space.to_screen(n.x, n.y)
                    dx, dy = abs(at.x() - box.center().x()) - box.width() / 2, abs(at.y() - box.center().y()) - box.height() / 2
                    off.append(math.hypot(max(0.0, dx), max(0.0, dy)) - n.radius * space.cam.s)
            assert min(off) < 60, (seed, name)


@pytest.mark.parametrize("room", [0, 2, 4])
def test_a_shape_leaves_its_neighbours_the_room_between_teams(room):
    from tabmancer.desktop.spacewhole import room_between

    dots = [F.Dot(f"{t}{i}", f"m{i}", t, i == 0) for t in "abc" for i in range(4)]
    every = {d.key: d for d in dots}
    at = F.lay_out(dots, {}, (1600.0, 900.0))
    air, apart = room_between(room)
    new = F.in_shape("grid", "b", at, every, None, air, apart)
    others = [spot for k, spot in at.items() if every[k].team != "b"]
    own = max(min(math.dist(a, b) for b in new.values() if b != a) for a in new.values())
    assert min(math.dist(a, b) for a in new.values() for b in others) >= own * apart * 0.7 - 0.1
    assert new.keys() == {k for k in at if every[k].team == "b"}  # nobody else moves


def test_a_shape_with_no_room_round_it_stands_as_near_as_before():
    dots = [F.Dot(f"{t}{i}", f"m{i}", t, i == 0) for t in [*(f"o{n}" for n in range(43)), "b", *(f"p{n}" for n in range(43))] for i in range(3)]
    every = {d.key: d for d in dots}
    at = {d.key: ((i % 20) * 110.0, (i // 20) * 95.0) for i, d in enumerate(dots)}
    new = F.in_shape("grid", "b", at, every, None, (90.0, 66.0), 1.6)
    assert new == F.in_shape("grid", "b", at, every)
