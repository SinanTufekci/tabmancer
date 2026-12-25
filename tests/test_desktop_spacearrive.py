"""A team just made comes into Space (desktop/spacearrive.py, GraphSpace.arrive): from the window it was made in to its
places, dozing till its sessions are open. Skipped without the desktop extra."""

import importlib
import math
import os
from dataclasses import replace
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPointF
from test_desktop_graphspace import closed, full_motion, made, members, qapp  # noqa: F401

from tabmancer import teams
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import spacearrive as A

NAMES = ("lead", "api", "ui", "tests")
ROSTER = {"new": ("2026-01-05T10:00:00", list(NAMES))}


def team() -> teams.Team:
    return teams.Team("new", "C:/work", "a goal", [teams.Member(n, lead=n == "lead", cli="codex" if n == "ui" else "claude")
                                                   for n in NAMES], created=ROSTER["new"][0])


def seen(space, names=NAMES):
    """Where the window over it has their heads."""
    return [(name, QPointF(space.mapToGlobal(QPointF(60 + 50 * i, 40))), 20.0) for i, name in enumerate(names)]


def turn(space, seconds: float) -> None:
    for _ in range(round(seconds / 0.02)):
        space.now.at += 0.02
        space.on_frame()


@pytest.fixture
def space(qapp):  # noqa: F811
    space, _ = made(qapp)
    space.set_members(members(), None, 1, {"shop": ("", list(NAMES))})
    turn(space, 2.0)
    return space


def at(space, name):
    n = space.space.nodes[f"new/{name}"]
    return space.to_screen(n.x, n.y)


def near(a: QPointF, b: QPointF, most: float) -> bool:
    return (a - b).manhattanLength() <= most


def test_the_next_colour_is_told_and_not_given_away(space):
    told = space.next_tint()
    assert told == space.next_tint("new") and told != space.tint("shop") and "new" not in space.tints
    assert space.tint("new") == told


def test_the_heads_leave_from_where_they_were_and_end_in_their_places_the_lead_last(space):
    space.arrive(team(), seen(space))
    for i, name in enumerate(NAMES):
        assert near(at(space, name), QPointF(60 + 50 * i, 40), 1.0)
        assert space.dot_at(space.space.nodes[f"new/{name}"], space.now())[1] * space.cam.s == pytest.approx(20.0)
        assert space.arrivals.words(f"new/{name}", space.now()) == 0
    lands = {name: space.arrivals.coming[f"new/{name}"].lands for name in NAMES}
    ties = [link for link in space.space.links.values() if link.a.startswith("new/")]
    assert len(ties) == 3 and all(link.born == lands["lead"] and link.lit_at < 0 for link in ties)  # no line in the air
    assert max(lands, key=lands.get) == "lead" and lands["lead"] - space.now() <= 1.01
    lead = space.space.nodes["new/lead"]
    assert space.pose_of(lead, space.now(), 20.0) == space.pose_of(replace(lead, turned=-math.inf), space.now(), 20.0)
    space.grab()
    turn(space, 0.5)
    space.grab()
    turn(space, A.FLIES + A.APART + A.RISES)
    assert not space.arrivals.coming
    for name in NAMES:
        n = space.space.nodes[f"new/{name}"]
        assert (n.x, n.y) == pytest.approx(space.space.place_of(n.key), abs=0.5) and n.fx is None
        assert n.face == "closed" and n.lead == (name == "lead")
    turn(space, 3.0)
    assert not space.space.running() and not space.reshaping(space.now())


def test_the_view_goes_straight_to_them_and_none_flies_past_its_place(space):
    """The view fitted the heads as they flew: it went out and in again, and they past their places and back."""
    space.focus("new")
    space.arrive(team(), seen(space))
    aim, way = (space.aim.x, space.aim.y, space.aim.s), {name: [at(space, name)] for name in NAMES}
    for _ in range(70):
        turn(space, 0.02)
        assert (space.aim.x, space.aim.y, space.aim.s) == pytest.approx(aim, abs=0.01)
        for name in NAMES:
            way[name].append(at(space, name))
    for name, spots in way.items():
        left = [math.dist(spot.toTuple(), spots[-1].toTuple()) for spot in spots]
        assert all(b <= a + 1.0 for a, b in pairwise(left)), name


def test_a_session_that_opens_is_the_same_head_awake_where_it_dozed(space):
    space.arrive(team(), seen(space))
    turn(space, 2.0)
    before = {k: (n, n.x, n.y) for k, n in space.space.nodes.items()}
    open_now = members("new", ("api",), {"api": "working"})
    space.set_members([*members(), *open_now], None, 2, {"shop": ("", list(NAMES)), **ROSTER})
    turn(space, 2.0)
    node, x, y = before["new/api"]
    assert space.space.nodes["new/api"] is node and node.live and node.state == "working" and node.session == "new-api-id"
    for key, (n, x, y) in before.items():  # nobody moved, nobody left
        assert space.space.nodes[key] is n and (n.x, n.y) == pytest.approx((x, y), abs=0.5)
    assert set(space.arrivals.expected) == {"new/lead", "new/ui", "new/tests"}


def test_one_that_opens_on_its_way_flies_on_and_has_its_face_there(space):
    space.arrive(team(), seen(space))
    turn(space, 0.3)
    space.set_members([*members(), *members("new", ("api",), {"api": "working"})], None, 2, ROSTER)
    node = space.space.nodes["new/api"]
    assert space.arrivals.flying("new/api", space.now()) and node.live and node.turned > space.now()
    spot = at(space, "api")
    turn(space, 0.02)
    assert near(at(space, "api"), spot, 90.0)  # no jump
    turn(space, 2.0)
    assert (node.x, node.y) == pytest.approx(space.space.place_of(node.key), abs=0.5)


def test_whoever_never_opens_goes_again_and_so_does_a_team_that_is_deleted(space):
    space.arrive(team(), seen(space))
    turn(space, 2.0)
    space.set_members(members(), None, 2, {"shop": ("", list(NAMES))})  # a reading begun before it was made
    assert "new" in space.teams()
    space.set_members(members(), None, 2, {"shop": ("", list(NAMES)), **ROSTER})
    assert "new" in space.teams() and space.space.rosters["new"] == ROSTER["new"]
    space.set_members(members(), None, 1, {"shop": ("", list(NAMES))})
    assert "new" not in space.teams() and not space.arrivals.expected
    space.arrive(team(), [])
    space.now.at += A.WAITS + 1
    space.set_members(members(), None, 2, {"shop": ("", list(NAMES)), **ROSTER})
    assert "new" not in space.teams()


@pytest.mark.parametrize("way", ["calm", "off", "hidden"])
def test_with_little_motion_or_out_of_sight_they_are_there_at_once(space, way):
    if way == "hidden":
        space.hide()
    else:
        space.set_motion(way)
    space.arrive(team(), seen(space))
    assert not space.arrivals.coming and {n.name for n in space.space.alive() if n.team == "new"} == set(NAMES)


def test_motion_turned_off_on_the_way_ends_it(space):
    space.arrive(team(), seen(space))
    turn(space, 0.2)
    space.set_motion("off")
    assert not space.arrivals.coming
    for n in space.space.alive():
        assert n.fx is None and (n.x, n.y) == pytest.approx(space.space.place_of(n.key), abs=0.5)


def test_those_the_window_did_not_show_grow_in_their_places_and_the_colour_is_kept(space):
    tint = G.TINTS[-1]
    space.arrive(team(), seen(space, ("api",)), tint)
    assert set(space.arrivals.coming) == {"new/api"} and space.tint("new") == tint
    turn(space, 2.0)
    assert {n.name for n in space.space.alive() if n.team == "new"} == set(NAMES)
    space.arrive(teams.Team("other", "", "", [teams.Member("a")]), [], tint)
    assert space.tint("other") != tint  # another team has it by now
