"""The whole space arranged at once (desktop/spacewhole.py), as the space does it (spacearrange.py) and as it is offered
(arrangepanel.py): nobody on another whatever is there and whatever the window; nothing kept by looking; what you pinned
stays; the way back. Skipped without the desktop extra."""

import importlib
import math
import os
from dataclasses import replace
from itertools import combinations

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.desktop import arrangepanel as P
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import look
from tabmancer.desktop import spacearrange as A
from tabmancer.desktop import spaceformation as F
from tabmancer.desktop import spacewhole as W

look.fonts_for_offscreen()
SIZES = {"small": (492.0, 510.0), "usual": (960.0, 700.0), "wide": (1980.0, 1140.0), "tall": (520.0, 1100.0)}
owners = []  # the panels' windows
MATES = (4, 11, 3, 6, 2, 5, 8, 3, 4, 7, 2, 5)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def full_motion(monkeypatch, qapp):
    monkeypatch.setattr(G, "motion", lambda: "full")
    yield
    for left in [*(w for w in QApplication.topLevelWidgets() if isinstance(w, G.GraphSpace | P.ArrangeMenu)), *owners]:
        left.close()
        left.deleteLater()
    owners.clear()
    qapp.processEvents()


def world(teams, lone, pinned=()):
    """Heads laid out as a new space is: (places, heads, who talks, how soon each wants you)."""
    dots = [F.Dot("YOU", "YOU", half=24.0, above=14.0, below=30.0, you=True)]
    for t in range(teams):
        for m in range(MATES[t]):
            dots.append(F.Dot(f"t{t}/{m}", f"m{m}", f"t{t}", m == 0, 47.0, 36.0 if m == 0 else 26.0, 50.0, f"p{t % 5}"))
    dots += [F.Dot(f"/s{i}", f"s{i}", "", False, 50.0, 26.0, 50.0, f"p{i % 7}") for i in range(lone)]
    talks = {(f"t{t}/0", f"t{t}/{m}"): 3 for t in range(teams) for m in range(1, MATES[t])}
    talks |= {("t0/0", f"t{t}/1"): 2 for t in range(2, teams, 3)}
    at = F.lay_out(dots, talks, (1200.0, 760.0))
    dots = {d.key: d for d in dots}
    for key in pinned:
        dots[key] = F.replace(dots[key], pinned=at[key])
    ranks = {key: i % 4 for i, key in enumerate(dots) if key != "YOU"}
    return at, dots, talks, ranks


def boxes_at(at, dots, far):
    return {k: W.box_of(b := W.block(k, {k: spot}, dots, far), b.now) for k, spot in at.items()}


def on_another(at, dots, far=1.0):
    """The heads whose boxes are into each other, as seen from so far out."""
    boxes = boxes_at(at, dots, far)
    return [(a, b) for a, b in combinations(at, 2) if min(boxes[a][2], boxes[b][2]) - max(boxes[a][0], boxes[b][0]) > 0.5
            and min(boxes[a][3], boxes[b][3]) - max(boxes[a][1], boxes[b][1]) > 0.5]


def far_of(at, dots, size):
    """From how far out all of it is seen, the words as large as they are there."""
    far = 1.0
    while far < 3.0:
        boxes = boxes_at(at, dots, far).values()
        if (max(b[2] for b in boxes) - min(b[0] for b in boxes)) <= size[0] * far and (
                max(b[3] for b in boxes) - min(b[1] for b in boxes)) <= size[1] * far:
            break
        far += 0.02
    return far


@pytest.mark.parametrize("kind", W.WHOLE)
@pytest.mark.parametrize("teams", [0, 1, 3, 7, 12])
def test_nobody_stands_on_another_and_the_words_have_room(kind, teams):
    for lone in (0, 12, 30) if teams < 7 else (1, 30):
        at, dots, talks, ranks = world(teams, lone)
        for name, size in SIZES.items():
            new = W.whole(kind, W.SUITS, at, dots, talks, size, ranks)
            assert new.keys() == at.keys()
            assert not on_another(new, dots)
            if name == "wide":  # there is ground for all their words: none is on another as it is seen
                assert not on_another(new, dots, far_of(new, dots, size))


def teams_apart(new, dots):
    """How much farther a team's nearest neighbour of another team is than its own heads are from each other: the least."""
    teams = {}
    for key, spot in new.items():
        if dots[key].team:
            teams.setdefault(dots[key].team, []).append(spot)
    own = {t: max(min(math.dist(a, b) for b in at if b != a) for a in at) for t, at in teams.items()}
    return {(a, b): min(math.dist(x, y) for x in teams[a] for y in teams[b]) / max(own[a], own[b]) for a, b in combinations(teams, 2)}


@pytest.mark.parametrize("room", [0, W.USUAL, len(W.ROOMS) - 1])
@pytest.mark.parametrize("kind", W.WHOLE)
def test_teams_stand_farther_from_each_other_than_their_own_heads(kind, room):
    for teams, size in ((3, "usual"), (6, "wide"), (12, "wide")):
        at, dots, talks, ranks = world(teams, 6)
        new = W.whole(kind, W.SUITS, at, dots, talks, SIZES[size], ranks, room=room)
        assert new.keys() == at.keys() and not on_another(new, dots)
        assert min(teams_apart(new, dots).values()) > (1.05 if kind == "tight" else 1.12), teams


@pytest.mark.parametrize("kind", W.WHOLE)
def test_the_wider_the_farther_the_teams_and_close_together_is_the_closest(kind):
    at, dots, talks, ranks = world(3, 3)
    names = {f"t{t}": (230.0, 70.0) for t in range(3)}

    def least(kind, room):
        return min(teams_apart(W.whole(kind, W.SUITS, at, dots, talks, SIZES["wide"], ranks, names=names, room=room), dots).values())

    all_of_them = [least(kind, room) for room in range(len(W.ROOMS))]
    assert all_of_them[0] < all_of_them[W.USUAL] < all_of_them[-1], all_of_them
    if kind != "tight":
        assert all(least("tight", room) < much for room, much in enumerate(all_of_them) if room)  # at the first stop all are as near as their names let them


@pytest.mark.parametrize("room", [0, W.USUAL, len(W.ROOMS) - 1])
def test_the_names_of_the_teams_never_touch(room):
    at, dots, talks, ranks = world(7, 3)
    names = {f"t{t}": (260.0 + 10 * t, 90.0) for t in range(7)}
    size = SIZES["wide"]
    for kind in W.WHOLE:
        new = W.whole(kind, W.SUITS, at, dots, talks, size, ranks, names=names, room=room)
        far = far_of(new, dots, size)
        spots = {}
        for team, name in names.items():
            own = [k for k in new if dots[k].team == team]
            spots[team] = (sum(new[k][0] for k in own) / len(own), min(new[k][1] - dots[k].above for k in own),
                           name[0 if far < W.SHORT_FROM else 1] * far)
        for a, b in combinations(spots.values(), 2):
            assert abs(a[1] - b[1]) > 20 * far or abs(a[0] - b[0]) - (a[2] + b[2]) / 2 >= 16 * far, kind


def test_the_teams_of_a_project_stand_nearer_than_others():
    at, dots, talks, ranks = world(4, 0)
    dots = {k: F.replace(d, project="one" if d.team in ("t0", "t1") else d.team) for k, d in dots.items()}
    apart = teams_apart(W.whole("projects", W.SUITS, at, dots, talks, SIZES["wide"], ranks), dots)
    assert apart["t0", "t1"] < min(much for pair, much in apart.items() if pair != ("t0", "t1"))


@pytest.mark.parametrize("kind", W.WHOLE)
def test_opened_and_closed_everyone_stays_at_their_side(kind):
    """The slider moved on an arrangement: who is left of whom and who is over whom stays, only the room between changes."""
    at, dots, talks, ranks = world(6, 4)
    names = {f"t{t}": (230.0, 70.0) for t in range(6)}

    def go(at, room, still=True):
        return W.whole(kind, W.SUITS, at, dots, talks, SIZES["wide"], ranks, names=names, room=room, still=still)

    def middles(at):
        teams = {}
        for key, spot in at.items():
            teams.setdefault(dots[key].team or key, []).append(spot)
        return {t: (sum(x for x, _ in s) / len(s), sum(y for _, y in s) / len(s)) for t, s in teams.items()}

    new, least = go(at, W.USUAL, still=False), {}
    for room in (0, 1, 2, 3, 4):
        was, new = middles(new), go(new, room)
        now = middles(new)
        assert new.keys() == at.keys() and not on_another(new, dots)
        for a, b in combinations(now, 2):
            for way in (0, 1):
                if abs(was[a][way] - was[b][way]) > 90 and abs(now[a][way] - now[b][way]) > 90:
                    assert (was[a][way] > was[b][way]) == (now[a][way] > now[b][way]), (a, b)
        least[room] = min(teams_apart(new, dots).values())
    assert least[0] < least[4] and least[0] > (1.05 if kind == "tight" else 1.12)


def test_opened_the_teams_of_a_project_still_stand_nearer():
    at, dots, talks, ranks = world(4, 0)
    dots = {k: F.replace(d, project="one" if d.team in ("t0", "t1") else d.team) for k, d in dots.items()}
    at = W.whole("projects", W.SUITS, at, dots, talks, SIZES["wide"], ranks)
    for room in (4, 0, 2):
        at = W.whole("projects", W.SUITS, at, dots, talks, SIZES["wide"], ranks, room=room, still=True)
        apart = teams_apart(at, dots)
        assert apart["t0", "t1"] < min(much for pair, much in apart.items() if pair != ("t0", "t1")), room


def test_two_on_one_spot_are_laid_afresh():
    at, dots, talks, ranks = world(3, 2)
    new = W.whole("grid", W.SUITS, dict.fromkeys(at, (0.0, 0.0)), dots, talks, SIZES["wide"], ranks, still=True)
    assert new.keys() == at.keys() and not on_another(new, dots)


def test_a_few_teams_use_the_room_there_is(monkeypatch):
    at, dots, talks, ranks = world(3, 4)

    def covered():
        boxes = boxes_at(W.whole("grid", W.SUITS, at, dots, talks, SIZES["wide"], ranks), dots, 1.0).values()
        return (max(b[2] for b in boxes) - min(b[0] for b in boxes)) * (max(b[3] for b in boxes) - min(b[1] for b in boxes))

    out = covered()
    assert out <= SIZES["wide"][0] * SIZES["wide"][1]
    monkeypatch.setattr(W, "ROOMS", tuple(replace(room, spread=1.0) for room in W.ROOMS))
    assert out > 1.2 * covered()


@pytest.mark.parametrize("each", (W.KEPT, *F.SHAPES))
def test_each_team_gets_its_shape_with_it(each):
    at, dots, talks, ranks = world(5, 6)
    for kind in ("grid", "needs", "tight"):
        new = W.whole(kind, each, at, dots, talks, SIZES["usual"], ranks)
        assert not on_another(new, dots)
        if each == W.KEPT:  # drawn out at most, never turned about
            turn = [math.atan2(p["t1/3"][1] - p["t1/0"][1], p["t1/3"][0] - p["t1/0"][0]) for p in (at, new)]
            assert turn[0] == pytest.approx(turn[1], abs=0.01)


def test_the_window_is_filled_wide_or_tall():
    at, dots, talks, ranks = world(6, 10)
    for kind in ("grid", "rows", "columns", "needs", "middle", "tight", "projects"):
        shapes = []
        for size in (SIZES["wide"], SIZES["tall"]):
            boxes = boxes_at(W.whole(kind, W.SUITS, at, dots, talks, size, ranks), dots, 1.0).values()
            shapes.append((max(b[2] for b in boxes) - min(b[0] for b in boxes)) / (max(b[3] for b in boxes) - min(b[1] for b in boxes)))
        assert shapes[0] > shapes[1], kind


def test_who_needs_you_stands_next_to_you():
    at, dots, talks, _ = world(4, 9)
    ranks = dict.fromkeys(dots, 2) | {"t1/7": 0, "/s4": 0, "/s0": 3, "/s1": 3, "t0/0": 1}
    new = W.whole("needs", W.SUITS, at, dots, talks, SIZES["usual"], ranks)
    by = sorted((k for k in new if k != "YOU"), key=lambda k: math.dist(new[k], new["YOU"]))
    assert {"/s4", "t1/7"} <= set(by[:4])
    assert min(math.dist(new[k], new["YOU"]) for k in ("/s0", "/s1")) > math.dist(new["/s4"], new["YOU"]) * 1.8


@pytest.mark.parametrize("kind", ["grid", "columns", "rows"])
def test_you_stand_at_the_head_of_the_lone_ones(kind):
    at, dots, talks, _ = world(3, 9)
    new = W.whole(kind, W.SUITS, at, dots, talks, SIZES["usual"], dict.fromkeys(dots, 2) | {"/s6": 0})
    lone = [k for k in new if not dots[k].team]
    top = min(new[k][1] for k in lone)
    read = sorted(lone, key=lambda k: ((new[k][1] - top + 10) // 40, new[k][0]))  # row by row
    assert read[:2] == ["YOU", "/s6"]


def test_those_of_a_project_stand_together():
    at, dots, talks, ranks = world(4, 14)
    new = W.whole("projects", W.SUITS, at, dots, talks, SIZES["wide"], ranks)

    def spread(places):
        return sum(math.dist(places[f"/s{i}"], places[f"t{i % 7}/0"]) for i in range(14) if i % 7 < 4)

    assert spread(new) < 0.75 * spread(at)


def test_the_largest_team_is_in_the_middle():
    at, dots, talks, ranks = world(6, 8)
    new = W.whole("middle", W.SUITS, at, dots, talks, SIZES["usual"], ranks)
    middle = {f"t{t}": math.hypot(sum(new[f"t{t}/{m}"][0] for m in range(MATES[t])) / MATES[t],
                                  sum(new[f"t{t}/{m}"][1] for m in range(MATES[t])) / MATES[t]) for t in range(6)}
    assert min(middle, key=middle.get) == "t1"


def test_teams_that_talk_stand_side_by_side():
    at, dots, _, ranks = world(6, 0)
    talks = {("t0/0", "t5/0"): 30, ("t2/0", "t4/0"): 30}
    new = W.whole("grid", W.SUITS, at, dots, talks, SIZES["usual"], ranks)
    apart = {(a, b): math.dist(new[f"t{a}/0"], new[f"t{b}/0"]) for a, b in combinations(range(6), 2)}
    assert (apart[0, 5] + apart[2, 4]) / 2 < sum(apart.values()) / len(apart)


@pytest.mark.parametrize("kind", W.WHOLE)
def test_who_is_pinned_stays_with_their_team_and_nobody_comes_on_them(kind):
    pinned = ("t1/3", "/s2", "/s5")
    at, dots, talks, ranks = world(4, 10, pinned)
    for each in (W.SUITS, "ring"):
        new = W.whole(kind, each, at, dots, talks, SIZES["usual"], ranks)
        assert not new.keys() & set(pinned)
        assert each or not any(k.startswith("t1/") for k in new)  # their team stays with them, or takes its shape there
        assert not on_another(at | new, dots)
    along = W.whole(kind, W.SUITS, at, dots, talks, SIZES["usual"], ranks, along=True)
    assert along.keys() == at.keys() and not on_another(along, dots)


def test_the_same_is_told_a_little_at_a_time_and_each_time():
    at, dots, talks, ranks = world(5, 12)
    for kind in W.WHOLE:
        once = W.whole(kind, W.SUITS, at, dots, talks, SIZES["usual"], ranks)
        work, parts = W.steps(kind, W.SUITS, at, dots, talks, SIZES["usual"], ranks), 0
        while True:
            try:
                next(work)
                parts += 1
            except StopIteration as done:
                assert done.value == once and parts > 5
                break
    assert W.whole("grid", W.SUITS, {}, {}) == {}


# --- in the space ----------------------------------------------------------------------------------------------------


def team(name, *mates):
    return [G.Member(name, n, n == "lead", session=f"{name}-{n}", model="sonnet 5.6", project=name) for n in ("lead", *mates)]


def alone(*titles):
    return [G.Member("", t, session=f"s-{t}", model="opus 5.6", project=t) for t in titles]


def people():
    return [*team("shop", "api", "ui", "tests"), *team("docs-site", "writer", "examples"), *team("mobile-app", "a", "b", "c", "d", "e"),
            *alone("login", "rate", "tokens", "refunds")]


def made(members=None, pins=None, wide=1200, high=800):
    clock = [100.0]
    space = G.GraphSpace(now=lambda: clock[0])
    space.set_canvas_mode(True)
    space.resize(wide, high)
    if pins:
        space.set_pinned_positions(pins)
    space.show()
    QApplication.processEvents()
    space.set_members(members or people())
    run(space, clock)
    return space, clock


def run(space, clock, most=600):
    space.frames.stop()
    for _ in range(most):
        clock[0] += 1 / 60
        space.on_frame()
        if not space.space.running() and abs(space.cam.s - space.aim.s) < 1e-3:
            break


def spots(space):
    return {n.key: (round(n.x, 1), round(n.y, 1)) for n in space.space.alive()}


def places(space, kind="grid", each=W.SUITS, along=False):
    told = space.told()
    return W.whole(kind, each, told.at, told.dots, told.talks, told.size, told.ranks, along)


def test_looking_shows_it_and_leaving_puts_back_all():
    space, clock = made()
    space.focus("shop")
    run(space, clock)
    was, homes, view = spots(space), space.homes_now(), (space.aim.x, space.aim.y, space.aim.s)
    told, moved = [], []
    space.homes_changed.connect(told.append)
    space.moved_by_hand.connect(lambda *step: moved.append(step))
    for kind in ("grid", "round"):  # from one to the next
        new = places(space, kind)
        space.try_whole(new)
        run(space, clock)
        assert all(math.dist(spots(space)[k], at) < 0.5 for k, at in new.items())
        assert space.focus_on() is None  # all of it is in view
        assert space.told().at == {k: pytest.approx(at, abs=0.1) for k, at in was.items()}  # the next one goes by where they live
    space.set_members(people())  # read again meanwhile: nothing jumps
    assert space.tried is not None
    space.try_whole()
    run(space, clock)
    assert spots(space) == was and space.homes_now() == homes and space.focused == "shop"
    assert (space.aim.x, space.aim.y, space.aim.s) == pytest.approx(view, abs=0.01)
    assert not told and not moved and not space.can_unarrange()


def test_somebody_new_ends_the_looking():
    space, clock = made()
    was = spots(space)
    space.try_whole(places(space))
    run(space, clock)
    space.set_members([*people(), *alone("newcomer")])
    run(space, clock)
    assert space.tried is None
    now = spots(space)
    assert {k: at for k, at in now.items() if k in was} == was and len(now) == len(was) + 1


def test_a_click_keeps_it_and_all_are_free_again():
    space, clock = made()
    was, moved = spots(space), []
    space.moved_by_hand.connect(lambda *step: moved.append(step))
    new = places(space, "rows")
    space.try_whole(new)
    run(space, clock, 5)
    assert space.arrange_whole(new)
    run(space, clock)
    kept = spots(space)
    assert all(math.dist(kept[k], at) < 0.6 for k, at in new.items())
    assert not any(n.pinned for n in space.space.alive()) and len(moved) == 1
    space.set_members(people())  # nothing holds them, nothing moves them
    run(space, clock)
    assert spots(space) == kept
    _, homes, pins = moved[0]
    space.put_back(homes, pins)  # Ctrl+Z
    run(space, clock)
    assert all(math.dist(spots(space)[k], was[k]) < 0.6 for k in was)


def test_as_it_was_goes_back_before_the_first_of_several():
    space, clock = made()
    was = spots(space)
    assert not space.can_unarrange() and not space.unarrange()
    for kind in ("columns", "tight", "round"):
        space.arrange_whole(places(space, kind))
        run(space, clock)
    assert space.can_unarrange() and space.unarrange()
    run(space, clock)
    assert all(math.dist(spots(space)[k], was[k]) < 0.6 for k in was) and not space.can_unarrange()


def test_the_pinned_stay_or_go_along_and_are_pinned_there():
    space, clock = made()
    space.pin_session("s-login")
    space.pin_session("docs-site-writer")
    was, pins = spots(space), dict(space.pinned_positions)
    space.arrange_whole(places(space, "tight"))
    run(space, clock)
    now = spots(space)
    assert now["/s-login"] == was["/s-login"] and now["docs-site/writer"] == was["docs-site/writer"] and space.pinned_positions == pins
    new, told = places(space, "grid", along=True), []
    space.pins_changed.connect(told.append)
    space.arrange_whole(new)
    assert spots(space)["/s-login"] == was["/s-login"]  # it glides there, no jump
    run(space, clock)
    assert space.pinned_positions["s-login"] == pytest.approx(new["/s-login"], abs=0.06) and told[-1] == space.pinned_positions
    assert spots(space)["/s-login"] == pytest.approx(new["/s-login"], abs=0.1) and space.space.nodes["/s-login"].pinned
    space.set_members(people())
    run(space, clock)
    assert spots(space)["/s-login"] == pytest.approx(new["/s-login"], abs=0.1)
    assert space.unarrange()
    run(space, clock)
    assert space.pinned_positions == pins and spots(space)["/s-login"] == was["/s-login"]


@pytest.mark.parametrize("calm", ["calm", "none"])
def test_without_motion_they_are_there_at_once(monkeypatch, calm):
    monkeypatch.setattr(G, "motion", lambda: calm)
    space, _ = made()
    new = places(space, "round")
    space.arrange_whole(new)
    assert all(math.dist(spots(space)[k], at) < 0.6 for k, at in new.items()) and not space.space.running()


def test_the_minimap_counts_as_a_panel():
    many = [*people(), *alone(*(f"more-{i}" for i in range(12)))]
    space, clock = made(many)
    corner = QRectF(12, 690, 160, 96)
    for kind in W.WHOLE:
        space.set_corner(QRectF())
        whole = space.whole_ground()
        space.set_corner(corner)
        assert space.whole_ground()[0] * space.whole_ground()[1] < whole[0] * whole[1]
        space.arrange_whole(places(space, kind))
        run(space, clock)
        nodes = space.space.alive()
        assert not space.on_map(nodes, space.cam), kind
        assert all(QRectF(0, 0, 1200, 800).contains(space.to_screen(n.x, n.y)) for n in nodes)


# --- worked out ahead, the panel, the menu ---------------------------------------------------------------------------


def test_all_are_worked_out_a_slice_at_a_time():
    space, _ = made()
    ahead, ready = A.Ahead(space), []
    ahead.ready.connect(ready.append)
    ahead.ask()
    ahead.timer.stop()
    first = ahead.of("tight")  # asked for before its turn: at once
    assert ready == ["tight"] and first == places(space, "tight")
    while ahead.under_way:
        ahead.go_on()
    assert sorted(ready) == sorted(W.WHOLE)
    made_before = ahead.made
    space.try_whole(ahead.of("grid"))
    ahead.ask()
    assert ahead.made is made_before  # looking changes nothing it goes by
    space.try_whole()
    ahead.ask(each="ring")
    assert ahead.made == {} and set(ahead.under_way) == set(W.WHOLE)
    ahead.stop()


def slide_of(space):
    owner = QWidget()
    owners.append(owner)
    ahead = A.Ahead(space, owner)
    return ahead, A.RoomSlide(space, ahead, owner)


def work(ahead):
    while ahead.under_way:
        ahead.go_on()
    ahead.timer.stop()


def lives(space):
    return {k: (h.x, h.y) for k, h in space.homes_now().items()}


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    return tmp_path / "config.json"


def test_the_arrangement_everyone_stands_in_opens_with_the_slider_and_is_kept_once(config):
    space, _ = made()
    ahead, slide = slide_of(space)
    steps = []
    before = lives(space)
    assert space.arrange_whole(ahead.of("grid"), "grid") and space.arranged_as() == "grid"
    space.moved_by_hand.connect(lambda *told: steps.append(told))
    was = lives(space)
    for room in (3, 4):
        slide.to(room)
        assert next(iter(ahead.under_way)) == "grid"  # the one on the map before the others
        work(ahead)
        assert space.tried is not None and space.space.spots == space.tried.spots | ahead.made["grid"]
    assert not steps and lives(space) == was  # nothing kept while it moves
    slide.let_go()
    assert len(steps) == 1 and space.tried is None and space.arranged_as() == "grid" and lives(space) != was
    assert A.load_room() == 4
    space.put_back(steps[0][1], steps[0][2])  # Ctrl+Z
    slide.undone()
    assert space.arranged_as() == "grid" and space.room == W.USUAL == A.load_room() and slide.kept == W.USUAL
    space.unarrange()
    now = lives(space)
    assert all(math.dist(now[k], spot) < 0.6 for k, spot in before.items())


def test_let_go_before_it_is_worked_out_it_is_kept_when_it_is(config):
    space, _ = made()
    ahead, slide = slide_of(space)
    space.arrange_whole(ahead.of("rows"), "rows")
    was = lives(space)
    slide.to(4)
    slide.let_go()
    ahead.timer.stop()
    assert lives(space) == was
    work(ahead)
    assert lives(space) != was and space.arranged_as() == "rows"


def test_back_at_the_same_stop_nothing_has_moved(config):
    space, _ = made()
    ahead, slide = slide_of(space)
    space.arrange_whole(ahead.of("rows"), "rows")
    was, steps = lives(space), []
    space.moved_by_hand.connect(lambda *told: steps.append(told))
    slide.to(4)
    work(ahead)
    slide.to(W.USUAL)
    slide.let_go()
    work(ahead)
    assert lives(space) == was and space.tried is None and not steps


def test_someone_moved_by_hand_stays_and_only_the_maps_change(config):
    space, _ = made()
    ahead, slide = slide_of(space)
    space.arrange_whole(ahead.of("grid"), "grid")
    key = next(n.key for n in space.space.alive() if n.team)
    x, y = space.space.spots[key]
    space.space.put({key: (x + 60.0, y)})
    assert space.arranged_as() == ""
    was = lives(space)
    ahead.ask()
    work(ahead)
    small = dict(ahead.shown)
    slide.to(0)
    assert ahead.shown == small  # not empty till the new ones are there
    work(ahead)
    slide.let_go()
    assert lives(space) == was and space.tried is None and ahead.shown != small and A.load_room() == 0


def test_the_one_looked_at_follows_the_slider(config):
    space, _ = made()
    ahead, slide = slide_of(space)
    slide.look("columns")
    work(ahead)
    first = dict(space.space.spots)
    was = lives(space)
    slide.to(4)
    work(ahead)
    assert space.space.spots != first
    slide.let_go()
    slide.look("")
    assert space.tried is None and lives(space) == was


@pytest.mark.parametrize("saved", ["7", "-1", '"wide"', "true", "2.5", "null", "[]"])
def test_a_broken_room_is_the_usual_one(config, saved):
    assert A.load_room() == W.USUAL
    config.write_text(f'{{"theme": "x", "space_room": {saved}}}', encoding="utf-8")
    assert A.load_room() == W.USUAL
    A.save_room(3)
    assert A.load_room() == 3 and '"theme"' in config.read_text(encoding="utf-8")


def test_the_slider_in_the_panel(config):
    space, _ = made()
    panel = panel_of(space)
    slide = A.RoomSlide(space, panel.ahead, panel)
    panel.roomed.connect(slide.to)
    panel.room_kept.connect(slide.let_go)

    def press(*keys):
        for key in keys:
            panel.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))

    assert panel.room.value() == W.USUAL and panel.room.focusPolicy() == Qt.FocusPolicy.NoFocus
    press(Qt.Key.Key_Plus, Qt.Key.Key_Plus, Qt.Key.Key_Plus)
    assert panel.room.value() == space.room == len(W.ROOMS) - 1 and A.load_room() == W.USUAL
    assert P.ROOM_NOT_YET.startswith(P.ROOM_TIP) and panel.room.toolTip() == P.ROOM_NOT_YET  # nothing is arranged
    press(*[Qt.Key.Key_Minus] * 9)
    assert panel.room.value() == space.room == 0
    press(Qt.Key.Key_Right)
    assert panel.maps.on and panel.room.value() == 0  # the arrows are the maps'
    panel.close()
    assert A.load_room() == 0
    assert panel.sizeHint().height() < 600 - 48 - 16


def panel_of(space):
    owner = QWidget()
    owner.resize(1200, 800)
    panel = P.ArrangePanel(owner, A.Ahead(space, owner), "#e07a5f")
    owners.append(owner)
    panel.open_at(QRect(0, 0, 1200, 800), 48, 0, False)
    return panel


def point(panel, kind, what=QEvent.Type.MouseMove):
    at = QPointF(panel.maps.box(kind).center())
    button = Qt.MouseButton.NoButton if what == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
    event = QMouseEvent(what, at, panel.maps.mapToGlobal(at), button, button, Qt.KeyboardModifier.NoModifier)
    (panel.maps.mouseMoveEvent if what == QEvent.Type.MouseMove else panel.maps.mouseReleaseEvent)(event)


def test_the_panel_looks_keeps_and_leaves():
    space, _ = made()
    panel = panel_of(space)
    looked, chosen = [], []
    panel.looked.connect(looked.append)
    panel.chosen.connect(chosen.append)
    point(panel, "rows")
    point(panel, "rows")
    point(panel, "tight")
    panel.maps.leaveEvent(QEvent(QEvent.Type.Leave))
    assert looked == ["rows", "tight", None] and not chosen
    point(panel, "needs", QEvent.Type.MouseButtonRelease)
    assert chosen == ["needs"] and panel.isHidden()


def test_the_panel_with_the_keys():
    space, _ = made()
    panel = panel_of(space)
    looked, chosen = [], []
    panel.looked.connect(looked.append)
    panel.chosen.connect(chosen.append)

    def press(*keys):
        for key in keys:
            panel.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))

    press(Qt.Key.Key_Return)
    assert not chosen  # nothing looked at yet
    press(Qt.Key.Key_Down, Qt.Key.Key_Down, Qt.Key.Key_Right, Qt.Key.Key_Return)
    assert looked == ["grid", "columns", "rows", None] and chosen == ["rows"]
    panel.open_at(QRect(0, 0, 1200, 800), 48, 0, True)
    assert panel.back.isEnabled() and panel.pins.isHidden()
    press(Qt.Key.Key_Escape)
    assert panel.isHidden() and chosen == ["rows"]


def test_a_shape_for_each_team_and_the_pinned_are_set_there():
    space, _ = made()
    space.pin_session("s-login")
    panel = panel_of(space)
    panel.open_at(QRect(0, 0, 1200, 800), 48, 1, False)
    assert panel.each[W.SUITS].isChecked() and not panel.pins.isHidden() and not panel.ahead.along
    panel.each["ring"].click()
    panel.pins.click()
    assert (panel.ahead.each, panel.ahead.along) == ("ring", True)
    assert [shape for shape, b in panel.each.items() if b.isChecked()] == ["ring"]
    assert "/s-login" in panel.ahead.of("grid")
    assert not panel.grab().isNull()


def test_the_menu_looks_and_keeps():
    space, _ = made()
    menu = P.ArrangeMenu(None, A.Ahead(space))
    looked, chosen = [], []
    menu.looked.connect(looked.append)
    menu.chosen.connect(chosen.append)
    by = {item.text(): item for item in menu.actions()}
    assert list(by) == list(A.NAMES.values())
    menu.hovered.emit(by["Columns"])
    menu.leaveEvent(QEvent(QEvent.Type.Leave))
    menu.triggered.emit(by["By project"])
    assert looked == ["columns", None] and chosen == ["projects"]


def test_every_arrangement_has_its_name_tip_and_picture(qapp):
    assert set(A.NAMES) == set(A.TIPS) == set(P.CELLS) == set(W.LAID) == set(W.WHOLE)
    pictures = [P.whole_icon(kind).pixmap(P.PICTURE).toImage() for kind in W.WHOLE]
    assert all(a != b for a, b in combinations(pictures, 2))


def test_tidied_up_the_teams_stand_apart_too():
    space, clock = made()
    steps = []
    space.moved_by_hand.connect(lambda *told: steps.append(told))
    space.arrange_again()
    run(space, clock)
    at, dots = dict(space.space.spots), {n.key: n.dot() for n in space.space.alive()}
    assert min(teams_apart(at, dots).values()) > 1.0 and len(steps) == 1
    space.put_back(steps[0][1], steps[0][2])


def test_a_name_that_would_run_into_another_is_shorter(monkeypatch):
    space, _ = made()
    space.arrange_whole(places(space, "grid"))
    space.grab()
    team, other = list(space.labels)[:2]
    said = []
    real = space.team_runs
    monkeypatch.setattr(space, "team_runs", lambda team, alive, s=None: said.append((team, s)) or real(team, alive, s))
    monkeypatch.setattr(space, "on_a_name", lambda name, box: name == team)
    space.cam.s = space.aim.s = 1.0
    space.changed()
    space.grab()
    assert (team, G.LABEL_FROM / 2) in said and (other, G.LABEL_FROM / 2) not in said
    monkeypatch.undo()
    space.labels = {"one": QRectF(0, 0, 100, 20), "two": QRectF(200, 0, 100, 20)}
    assert space.on_a_name("one", QRectF(0, 0, 220, 20)) and not space.on_a_name("one", QRectF(0, 0, 190, 20))


@pytest.mark.parametrize("teams", [3, 8, 12])
def test_tidied_up_no_team_is_in_among_another(teams):
    at, dots, talks, ranks = world(teams, 6)
    names = {f"t{t}": (230.0, 70.0) for t in range(teams)}
    new = W.whole("tight", W.KEPT, at, dots, talks, SIZES["usual"], ranks, names=names, tidy=True)
    assert new.keys() == at.keys() and not on_another(new, dots)
    boxes = {}
    for key, (x, y) in new.items():
        if team := dots[key].team:
            left, top, right, bottom = boxes.get(team, (x, y, x, y))
            boxes[team] = min(left, x), min(top, y), max(right, x), max(bottom, y)
    for a, b in combinations(boxes.values(), 2):
        assert a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]


def test_known_again_when_it_is_next_up(config):
    space, _ = made()
    ahead, slide = slide_of(space)
    ahead.ask(each="ring")
    space.arrange_whole(ahead.of("grid"), "grid")
    slide.remember("grid")
    homes = space.homes_now()

    def next_time():
        later, _ = made()
        later.space.homes.update({k: F.replace(h) for k, h in homes.items()})
        return later, *slide_of(later)

    later, ahead, slide = next_time()
    assert later.arranged_as() == "grid" and ahead.each == "ring"
    later.arrange(force=True)
    was = lives(later)
    slide.to(4)
    work(ahead)
    slide.let_go()
    assert lives(later) != was and later.arranged_as() == "grid"
    key = next(k for k in homes if not k.startswith("team:") and k != "YOU")
    homes[key].x += 40.0  # moved by hand since
    assert next_time()[0].arranged_as() == ""


@pytest.mark.parametrize("stood", ["7", "null", '{"kind": "spiral", "each": "", "at": {}}', '{"kind": "grid", "each": 3, "at": {}}',
                                   '{"kind": "grid", "each": "", "at": {"a": [1]}}', '{"kind": "grid", "each": "", "at": {"a": [1, NaN]}}',
                                   '{"kind": [], "each": "", "at": {}}'])
def test_a_broken_arrangement_is_none(config, stood):
    (config.parent / A.PLACES).write_text(f'{{"space_arranged": {stood}}}', encoding="utf-8")
    assert A.load_stood() is None
    space, _ = made()
    slide_of(space)
    assert space.arranged_as() == ""


@pytest.mark.parametrize("kind", W.WHOLE)
def test_no_wider_than_where_the_names_are_read(kind):
    """In a small window the stops at the right end where the names would fade out."""
    at, dots, talks, ranks = world(5, 6)
    fars = [W.far_out(W.whole(kind, W.SUITS, at, dots, talks, (402.0, 444.0), ranks, room=room), dots, (402.0, 444.0)) for room in (0, 4)]
    assert fars[1] <= max(W.READ_FROM, fars[0] + 0.35)


def test_a_narrow_window_is_arranged_between_its_panels():
    space, _ = made()
    space.set_canvas_mode(True)
    space.resize(900, 600)
    space.set_hud_margins(272, 226)
    assert space.whole_ground()[0] <= 900 - 272 - 226
