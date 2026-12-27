"""The floor of the space as messages use it (ground): what is taken, the ways round it, whose turn it is."""

from __future__ import annotations

import importlib
import math
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import graphspace, look
from tabmancer.desktop import ground as G

SKY = (0.0, 0.0, 900.0, 600.0)


def touch(a: G.Box, b: G.Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def some_map(seed: int, words: int = 40, heads: int = 14) -> G.Taken:
    rng = random.Random(seed)
    boxes = []
    for _ in range(words):
        x, y = rng.uniform(0, 840), rng.uniform(0, 580)
        boxes.append((x, y, x + rng.uniform(30, 110), y + rng.uniform(12, 30)))
    return G.Taken(SKY, boxes, [(f"t/{n}", rng.uniform(30, 870), rng.uniform(30, 570), 18.0) for n in range(heads)])


# --- what is taken

def test_nothing_taken_is_all_free():
    taken = G.Taken(SKY)
    assert taken.is_free((10, 10, 200, 100)) and not taken.on_words((10, 10, 200, 100))
    assert taken.free_near(450, 300, 60, 50) is not None


def test_a_word_is_never_called_free():
    taken = G.Taken(SKY, [(100.5, 100.5, 180.2, 114.7)])
    for box in ((90, 90, 101, 101), (180, 114, 190, 120), (120, 104, 130, 108), (60, 60, 300, 300)):
        assert taken.on_words(box) and not taken.is_free(box)
    assert taken.is_free((100, 130, 180, 150))


def test_a_head_is_taken_but_no_word():
    taken = G.Taken(SKY, heads=[("shop/api", 300.0, 300.0, 18.0)])
    assert not taken.is_free((290, 290, 310, 310)) and not taken.on_words((290, 290, 310, 310))


def test_near_a_word_or_a_head():
    taken = G.Taken(SKY, [(300, 300, 360, 312)], [("a/x", 600.0, 300.0, 18.0)])
    on = taken.near((2, 3, 2, 1))
    assert on(330, 306) and on(292, 306) and on(330, 326) and not on(330, 340) and not on(270, 306)
    assert on(600, 300) and not on(600, 330) and taken.near((0, 0, 0, 0), clear=20)(600, 330)
    assert not taken.near((0, 0, 0, 0), ("a/x",))(600, 300)


def test_off_the_open_sky_nothing_is_free():
    taken = G.Taken((100.0, 50.0, 700.0, 500.0), [(0, 0, 90, 40), (690, 480, 900, 700)])  # these lie over its edge
    assert not taken.is_free((90, 100, 150, 150)) and not taken.is_free((650, 100, 710, 150))
    assert taken.near(G.FOOTPRINT)(20, 20) and taken.near(G.FOOTPRINT)(710, 100)
    x0, y0, x1, y1 = taken.free_near(60, 20, 80, 60)
    assert x0 >= 100 and y0 >= 50 and x1 <= 700 and y1 <= 500


@pytest.mark.parametrize("sky", [(0, 0, 0, 0), (0, 0, 5, 5), (10, 10, 4, 4)])
def test_a_map_with_no_room_at_all(sky):
    taken = G.Taken(sky, [(0, 0, 50, 50)], [("a/b", 2.0, 2.0, 18.0)])
    assert taken.free_near(2, 2, 30, 30) is None and not taken.is_free((0, 0, 30, 30))


@pytest.mark.parametrize("seed", range(12))
def test_free_ground_touches_nothing_and_none_is_much_nearer(seed):
    taken = some_map(seed)
    rng = random.Random(seed + 100)
    for wide, tall in ((56, 49), (120, 110)):
        x, y = rng.uniform(0, 900), rng.uniform(0, 600)
        box = taken.free_near(x, y, wide, tall)

        def away(b: G.Box, x: float = x, y: float = y) -> float:
            return math.hypot((b[0] + b[2]) / 2 - x, (b[1] + b[3]) / 2 - y)

        tried = [(i, j, i + wide, j + tall) for i in range(0, 900 - wide, 5) for j in range(0, 600 - tall, 5)]
        free = [b for b in tried if taken.is_free(b)]
        if box is None:
            # what it keeps clear is up to a cell and a half wider than was asked for
            assert not any(taken.is_free((b[0] - 9, b[1] - 9, b[2] + 9, b[3] + 9)) for b in free)
            continue
        assert taken.is_free(box) and box[2] - box[0] == pytest.approx(wide) and box[3] - box[1] == pytest.approx(tall)
        roomy = [b for b in free if taken.is_free((b[0] - 9, b[1] - 9, b[2] + 9, b[3] + 9))]
        if roomy:
            assert away(box) <= min(map(away, roomy)) + G.CELL  # it looks in steps of a cell


def test_free_ground_no_farther_than_asked_and_off_a_way():
    taken = G.Taken(SKY, [(200, 200, 600, 400)])
    assert taken.free_near(400, 300, 60, 50, far=40) is None
    first = taken.free_near(100, 100, 60, 50)
    other = taken.free_near(100, 100, 60, 50, off=[(60, 60, 140, 140)])
    assert touch(first, (60, 60, 140, 140)) and not touch(other, (60, 60, 140, 140))
    assert taken.is_free(first)  # what was asked for once is not taken for good


def test_free_ground_where_a_place_costs_more():
    taken = G.Taken(SKY)
    under = taken.free_near(450, 300, 60, 50, cost=lambda x, y: 500.0 if y <= 300 else math.hypot(x - 450, y - 300))
    assert (under[1] + under[3]) / 2 > 300


def test_the_grid_is_made_once_for_where_things_stand():
    made = []

    def make() -> G.Taken:
        made.append(1)
        return G.Taken(SKY)

    keeper = G.Keeper()
    first = keeper.get(("a", 1.0), make)
    assert keeper.get(("a", 1.0), make) is first and len(made) == 1
    assert keeper.get(("a", 1.1), make) is not first and len(made) == 2
    keeper.drop()
    keeper.get(("a", 1.1), make)
    assert len(made) == 3


@pytest.fixture
def space(monkeypatch):
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication(["tabmancer-tests"])
    monkeypatch.setattr(graphspace, "motion", lambda: "full")
    clock = [100.0]
    made = graphspace.GraphSpace(now=lambda: clock[0])
    made.set_canvas_mode(True)
    made.resize(1200, 800)
    made.show()
    app.processEvents()
    made.set_members([graphspace.Member(team, name, name == "lead", session=f"{team}-{name}", model="sonnet 5.6")
                      for team in ("shop", "docs") for name in ("lead", "api", "ui")])
    for _ in range(2000):
        if not made.frames.isActive():
            break
        clock[0] += 0.016
        made.on_frame()
    made.grab()  # its words have their places once they are drawn
    yield made
    made.close()
    made.deleteLater()
    app.processEvents()


def test_what_stands_in_the_real_space_is_taken(space):
    space.set_corner(QRectF(20, 600, 160, 110))
    taken = G.taken_in(space)
    heads = {head[0]: head for head in taken.heads}
    assert {"shop/lead", "shop/api", "docs/ui"} <= heads.keys()
    assert space.said_at and all(taken.on_words((q.left(), q.top(), q.right(), q.bottom())) for q in space.said_at)
    assert taken.on_words((30, 620, 60, 640))  # the small map
    for key, x, y, _ in taken.heads:
        assert not taken.is_free((x - 5, y - 5, x + 5, y + 5)), key
        box = taken.free_near(x, y, 56, 49)
        assert not any(touch(box, (q.left(), q.top(), q.right(), q.bottom())) for q in space.said_at)
    way = G.way_between(heads["shop/lead"], heads["shop/api"], taken)
    assert way.long > 5


# --- the way

A, B = ("shop/lead", 200.0, 300.0, 18.0), ("shop/api", 500.0, 300.0, 15.0)


def test_a_free_way_is_straight_from_rim_to_rim():
    way = G.way_between(A, B, G.Taken(SKY, heads=[A, B]))
    assert all(y == pytest.approx(300) for _, y in way.points)
    assert way.points[0][0] > 218 and way.points[-1][0] < 485
    assert way.long == pytest.approx(way.points[-1][0] - way.points[0][0])
    x, y, dx, dy = way.at(way.long / 2)
    assert (y, dx, dy) == pytest.approx((300, 1, 0)) and way.points[0][0] < x < way.points[-1][0]


def test_a_way_goes_round_a_name_and_a_head():
    name = (310.0, 285.0, 390.0, 310.0)
    taken = G.Taken(SKY, [name], [A, B])
    way = G.way_between(A, B, taken)
    assert not any(name[0] <= x <= name[2] and name[1] <= y <= name[3] for x, y in way.points)
    third = ("shop/ui", 350.0, 300.0, 15.0)
    way = G.way_between(A, B, G.Taken(SKY, heads=[A, B, third]))
    assert min(math.dist(spot, third[1:3]) for spot in way.points) > 15


def test_the_links_own_line_is_taken_when_it_is_clear():
    line = [(200 + 10 * i, 300 - 40 * math.sin(math.pi * i / 30)) for i in range(31)]
    way = G.way_between(A, B, G.Taken(SKY, heads=[A, B]), line=line)
    assert set(way.points) <= set(line)
    way = G.way_between(A, B, G.Taken(SKY, [(330, 250, 380, 270)], [A, B]), line=line)
    assert not set(way.points) <= set(line)


def test_a_long_message_takes_the_longer_way():
    taken = G.Taken(SKY, heads=[A, B])
    assert G.way_between(A, B, taken, bow=52).long > G.way_between(A, B, taken).long + 5


@pytest.mark.parametrize("b", [("x/b", 200.0, 300.0, 15.0), ("x/b", 225.0, 300.0, 15.0), ("x/b", 246.0, 300.0, 15.0)])
def test_two_who_all_but_touch(b):
    way = G.way_between(A, b, G.Taken(SKY, heads=[A, b]))
    assert way.points and all(map(math.isfinite, way.at(5.0)))
    way.cells(21, 7)


def test_a_way_with_words_everywhere_is_still_a_way():
    taken = G.Taken(SKY, [(0, 0, 900, 600)], [A, B])
    assert G.way_between(A, B, taken).long > 200


def test_the_squares_under_a_way():
    way = G.Way([(100.0, 100.0), (200.0, 100.0)])
    cells = way.cells(14, 7, (3.0, 2.0))
    assert len({(i, j) for i, j, _, _ in cells}) == len(cells)
    assert [j for _, j, _, _ in cells] == sorted(j for _, j, _, _ in cells)  # the farthest up first
    for i, j, along, aside in cells:
        x, y = 3 + i * 7, 2 + j * 7
        assert abs(y - 100) <= 14 + 7 and abs(x - 100 - along) <= 7 and aside <= 14


def test_a_way_goes_along_with_the_view():
    way = G.Way([(100.0, 100.0), (160.0, 180.0)])
    nearer = way.through(lambda x, y: (2 * x + 5, 2 * y - 3))
    assert nearer.points == ((205.0, 197.0), (325.0, 357.0)) and nearer.long == pytest.approx(200)


# --- the squares

def painted(put) -> QImage:
    image = QImage(60, 60, QImage.Format.Format_RGB32)
    image.fill(QColor(look.GROUND))
    p = QPainter(image)
    put(p)
    p.end()
    return image


def test_a_square_stands_and_one_in_the_air_does_not():
    taken = G.Taken((0, 0, 60, 60))
    stands = painted(lambda p: G.Squares(p, taken).put(20, 30, 6, 10, "#80c040", 1.0))
    assert stands.pixelColor(22, 22).name() == "#80c040"  # its top, ten pixels up
    front = stands.pixelColor(22, 32)
    assert front.name() not in ("#80c040", QColor(look.GROUND).name())
    flies = painted(lambda p: G.Squares(p, taken).put(20, 30, 6, 10, "#80c040", 1.0, flies=True))
    assert flies.pixelColor(22, 32).name() == QColor(look.GROUND).name()


def test_nothing_is_painted_over_a_word_or_when_unseen():
    ground = painted(lambda p: None)
    taken = G.Taken((0, 0, 60, 60), [(18, 18, 40, 30)])
    assert painted(lambda p: G.Squares(p, taken).put(20, 34, 6, 10, "#80c040", 1.0)) == ground
    assert painted(lambda p: G.Squares(p, taken).put(2, 40, 6, 0, "#80c040", 0.01)) == ground
    assert painted(lambda p: G.Squares(p, taken).put(2, 40, 6, 0, "#80c040", 0.9)) != ground


def test_a_teams_shades_go_from_the_ground_to_its_colour():
    shades = G.shades("#80c040")
    assert shades[0].name() == QColor(look.GROUND).name() and shades[-1].name() == "#80c040"
    assert QColor(G.lighter("#80c040")).lightness() > QColor("#80c040").lightness()
    assert [G.side_at(z) for z in (0.2, 1.0, 3.0)] == [6, 7, 9]


# --- whose turn it is

def stage(still: bool = False) -> G.Stage:
    return G.Stage(lambda said: 2.0 + min(3.0, said.size / 100), still)


def test_one_scene_and_the_rest_are_signs():
    s = stage()
    assert s.say(G.Said("a/x", "a/y", 0.0), 0.0) == "scene"
    assert [s.say(G.Said(f"b/{n}", "b/lead", 0.1), 0.1) for n in range(4)] == ["sign"] * 4
    assert s.scene.a == "a/x" and len(s.signs) == 4
    s.step(1.5)
    assert s.scene is not None and not s.signs
    s.step(2.0)
    assert s.scene is None and s.after(2.0) is None


def test_what_follows_within_a_minute_is_a_sign():
    s = stage()
    assert s.say(G.Said("a/x", "a/y", 0.0), 0.0) == "scene"
    assert s.say(G.Said("a/x", "a/y", 30.0), 30.0) == "sign"
    assert s.say(G.Said("a/x", "a/y", 80.0), 80.0) == "sign"  # a minute after the last word, not after the scene
    assert s.say(G.Said("a/x", "a/y", 141.0), 141.0) == "scene"


def test_an_answer_is_a_scene_of_its_own_and_waits_for_the_question_to_end():
    s = stage()
    s.say(G.Said("a/x", "a/y", 0.0), 0.0)
    assert s.say(G.Said("a/y", "a/x", 1.0), 1.0) == "waits"
    s.step(1.9)
    assert s.scene.a == "a/x"
    s.step(2.0)
    assert (s.scene.a, s.scene.start, s.next) == ("a/y", 2.0, None)


def test_one_of_those_who_were_all_told_answers():
    s = stage()
    s.say(G.Said("a/lead", "", 0.0, to=("a/x", "a/y")), 0.0)
    assert s.say(G.Said("b/x", "a/lead", 0.5), 0.5) == "sign"
    assert s.say(G.Said("a/y", "a/lead", 1.0, answer=True), 1.0) == "waits"


def test_your_own_message_waits_before_an_answer():
    s = stage()
    s.say(G.Said("a/x", "a/y", 0.0), 0.0)
    s.say(G.Said("a/y", "a/x", 0.5), 0.5)
    assert s.say(G.Said("you", "b/z", 1.0, special=True), 1.0) == "waits"
    assert [(x.a, x.b) for x in s.signs] == [("a/y", "a/x")]  # what waited is a sign now, not lost
    assert s.say(G.Said("you", "b/w", 1.1, special=True), 1.1) == "sign"
    s.step(2.0)
    assert s.scene.b == "b/z"
    assert s.say(G.Said("you", "b/z", 10.0, special=True), 10.0) == "scene"  # each of yours, however soon


def test_nothing_waits_long():
    s = G.Stage(lambda said: 9.0)
    s.say(G.Said("a/x", "a/y", 0.0), 0.0)
    assert s.say(G.Said("a/y", "a/x", 1.0), 1.0) == "sign"
    assert s.next is None


def test_an_old_message_is_not_shown():
    s = stage()
    assert s.say(G.Said("a/x", "a/y", 0.0), 30.0) == "" and s.after(30.0) is None


def test_nobody_talks_and_nothing_runs():
    s = stage()
    assert s.after(0.0) is None
    s.say(G.Said("a/x", "a/y", 0.0), 0.0)
    assert s.after(0.5) == 0.0
    assert s.after(100.0) is None
    s.step(200.0)
    assert not s.last  # nor is anything kept of it


def test_with_motion_reduced_a_scene_is_one_picture():
    s = stage(still=True)
    assert s.say(G.Said("a/x", "a/y", 0.0, size=900), 0.0) == "scene"
    assert s.scene.long == G.STILL and s.after(0.0) == pytest.approx(G.STILL)  # drawn once, and once more to go
    assert s.after(G.STILL) is None
    s.say(G.Said("a/x", "a/y", 5.0), 5.0)
    assert s.after(5.0) == pytest.approx(G.STILL_SIGN)
    s.calm(False, 5.1)
    assert s.after(5.1) is None


def test_a_dot_that_goes_takes_its_scene_with_it():
    s = stage()
    s.say(G.Said("a/x", "a/y", 0.0), 0.0)
    s.say(G.Said("b/x", "b/y", 0.1), 0.1)
    s.forget("a/y")
    assert s.scene is None and len(s.signs) == 1
    s.clear()
    assert s.after(0.2) is None


def test_the_sign_goes_towards_whom_it_is_for():
    way = G.Way([(0.0, 0.0), (100.0, 0.0)])
    early, late = G.sign_on(way, 0.2), G.sign_on(way, 0.8)
    assert early[0][2] > early[2][2] and late[2][2] > late[0][2] and early[0][0] < early[1][0] < early[2][0]
    assert [seen for _, _, seen in G.sign_on(way, 1.0)] == pytest.approx([0, 0, 0], abs=1e-3)
    assert [seen for _, _, seen in G.sign_on(way, 0.0, still=True)] == [1, 1, 1]
