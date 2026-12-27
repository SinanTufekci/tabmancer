"""The space's messages as bodies of squares (flowing), the comets of before with TABMANCER_FLOW=0: whose turn it is, how they go along
with the map, and what is left as it was without the switch."""

import importlib
import math
import os
from dataclasses import replace
from itertools import combinations, pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import flowing, look, pixelflow
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.spacemessages import Spoken

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def made(monkeypatch, on: bool = True):
    monkeypatch.setenv("TABMANCER_FLOW", "" if on else "0")
    clock = Clock()
    space = G.GraphSpace(clock)
    space.resize(900, 560)
    space.show()
    space.set_members([
        G.Member("shop", "lead", True, "idle", session="s1"), G.Member("shop", "api", session="s2"),
        G.Member("shop", "ui", session="s3"), G.Member("blog", "lead", True, "idle", session="b1"),
        G.Member("", "tidy the notes", session="n1", project="notes")])
    space.clock = clock
    fly(space, 60, till_still=True)
    return space


@pytest.fixture
def space(qapp, monkeypatch):
    space = made(monkeypatch)
    yield space
    space.close()
    space.deleteLater()


def fly(space, seconds: float, till_still: bool = False) -> None:
    end = space.clock.at + seconds
    while space.clock.at < end and not (till_still and not space.frames.isActive()):
        space.clock.at += 0.016
        space.on_frame()


def head(space, key):
    n = space.space.nodes[key]
    at = space.to_screen(n.x, n.y)
    return at.x(), at.y()


def test_with_the_switch_off_all_is_as_it_was(qapp, monkeypatch):
    space = made(monkeypatch, on=False)
    space.send("shop/lead", "shop/api", Spoken("shop/lead", "shop/api", "done"))
    assert space.flows is None and len(space.flights) == 1
    assert space.shoot_to_session("s2") and len(space.user_shots) == 1
    space.close()
    space.deleteLater()


@pytest.mark.parametrize("a, b", [("shop/lead", "shop/api"), ("shop/api", "blog/lead"), ("/n1", "shop/ui"), (G.YOU, "shop/ui")])
def test_a_message_goes_from_the_one_head_into_the_other_and_is_gone(space, a, b):
    space.send(a, b, Spoken(a, b, "question"))
    (going,) = space.flows.going
    assert not space.flights and not space.user_shots and not space.space_rings
    assert (going.kind == "own") == (a == G.YOU)
    fly(space, 0.6)
    assert math.dist(going.nose, head(space, a)) < 90 and space.frames.isActive()
    noses = []
    while space.flows.going:
        assert not space.grab().isNull()
        fly(space, 0.03)
        noses += [going.nose] if going.nose else []
        assert space.clock.at < 200
    assert math.dist(noses[-1], head(space, b)) < 12
    fly(space, 20, till_still=True)
    assert not space.flying(space.clock.at)


def test_what_is_drawn_anew_holds_the_squares_that_are_drawn(space):
    space.send("shop/lead", "shop/api", Spoken("shop/lead", "shop/api", "report", 1.0))
    seen = 0
    while space.flows.going:
        fly(space, 0.05)
        rects = space.flight_rects()
        for frame in (g.frame for g in space.flows.going):
            for q in (*frame.under, *frame.over):
                assert any(r.contains(round(q.x), round(q.y)) for r in rects)
                seen += 1
    assert seen > 1000


def test_the_same_two_speak_one_after_the_other_and_a_flood_stays_out(space):
    for _ in range(5):
        space.send("shop/lead", "shop/api", Spoken("shop/lead", "shop/api"))
    going = list(space.flows.going)
    assert len(going) == flowing.SAME_WAY and going[-1].weight > 0.35  # what found no room makes the last one longer
    while space.flows.going:
        fly(space, 0.05)
        assert space.clock.at < 200
    assert all(b.start - a.start > a.flow.passes for a, b in pairwise(going))


def test_to_all_leaves_as_one_and_others_a_moment_apart(space):
    to = ["shop/api", "shop/ui", "blog/lead"]
    for nth, b in enumerate(to):
        space.send("shop/lead", b, Spoken("shop/lead", b, "all", 0.5, len(to), nth))
    assert len({(g.start, g.seed) for g in space.flows.going}) == 1
    space.flows.clear()
    space.send("shop/lead", "shop/api")
    space.send("shop/ui", "blog/lead")
    a, b = space.flows.going
    assert b.start - a.start == pytest.approx(flowing.APART) and a.seed != b.seed


def test_many_at_once_are_made_a_few_in_a_frame_before_any_leaves(space):
    keys = [k for k in space.space.nodes if k != G.YOU]
    for a, b in combinations(keys, 2):
        space.send(a, b, Spoken(a, b, "answer"))
    going, before = list(space.flows.going), 0
    assert len(going) == 10
    while any(g.flow is None for g in going):
        fly(space, 0.016)
        ready = sum(g.flow is not None for g in going)
        assert ready - before <= flowing.MADE
        before = ready
    breath = pixelflow.KINDS["answer"].breath
    assert space.clock.at < going[-1].start + breath


def test_it_goes_along_with_the_map_and_a_dragged_head(space):
    space.send("shop/lead", "shop/api")
    fly(space, 1.2)
    (going,) = space.flows.going
    flow, was = going.flow, going.nose
    space.cam.x += 40 / space.cam.s
    space.flows.step(space.clock.at)
    assert going.flow is flow
    assert (going.nose[0] - was[0], going.nose[1] - was[1]) == (pytest.approx(-40, abs=0.01), pytest.approx(0, abs=0.01))
    n, before = space.space.nodes["shop/api"], going.frame.boxes[0]
    n.x += 60
    space.flows.step(space.clock.at)
    assert going.flow is flow and going.frame.boxes[0][2] > before[2]


def test_a_head_that_closes_ends_what_comes_to_it_and_not_what_it_said(space):
    space.send("shop/lead", "shop/api")
    space.send("shop/lead", "shop/ui")
    fly(space, 0.5)
    space.space.nodes["shop/ui"].gone = space.clock.at
    fly(space, pixelflow.APART_IN + 0.02)
    (going,) = space.flows.going
    assert going.b == "shop/api" and going.frame.boxes
    api = head(space, "shop/api")
    space.drop("shop/lead")
    noses = []
    while space.flows.going:
        fly(space, 0.016)
        assert not space.grab().isNull()
        noses += [going.nose] if going.nose else []
    assert max(math.dist(a, b) for a, b in pairwise(noses)) < 20 and math.dist(noses[-1], api) < 12


def test_with_motion_reduced_one_still_body_and_no_frames(space):
    space.mode = "calm"
    space.send("shop/lead", "blog/lead")
    (going,) = space.flows.going
    assert not space.lively() and going.flow.still
    space.grab()
    first = [*going.frame.under, *going.frame.over]
    space.clock.at += 1.0
    space.grab()
    assert first and first == [*going.frame.under, *going.frame.over]
    assert not space.flows.busy()
    space.clock.at += 1.0
    space.grab()
    assert not going.frame.under and not going.frame.over
    space.send("shop/lead", "shop/api")  # and it is let go with the next one
    assert [g.b for g in space.flows.going] == ["shop/api"]
    space.clock.at += 1.0
    space.send("shop/ui", "shop/api")  # each in its own time: this one does not hold the one before it
    assert space.flows.rests(space.clock.at) == pytest.approx(pixelflow.STILL - 1.0)
    space.flows.clear()
    for _ in range(flowing.AT_ONCE + 5):  # however many come, the newest is seen, and at once
        space.clock.at += 0.1
        space.send("shop/lead", "shop/api")
        assert [g.start for g in space.flows.going] == [space.clock.at]


def test_a_head_hears_of_what_it_speaks_and_gets(space):
    space.send("shop/lead", "shop/api")
    fly(space, 1.0)
    (spoken,), (heard,) = (list(space.flows.news(k, space.clock.at)) for k in ("shop/lead", "shop/api"))
    assert spoken.speaks and not heard.speaks and spoken.share > heard.share
    assert not list(space.flows.news("shop/ui", space.clock.at))


def test_the_still_picture_is_kept_and_only_the_messages_ground_is_drawn(space):
    space.tie("shop/api", "shop/ui", "bus", 1.0)
    space.grab()
    space.send("shop/api", "shop/ui")
    fly(space, 0.8)
    space.grab()
    was, asked = space.cache, []
    space.update = lambda *rect: asked.append(rect)
    fly(space, 0.1)
    del space.update
    assert space.cache is was and asked and all(len(r) == 1 and r[0].width() < space.width() / 2 for r in asked)


def test_yours_flies_once_though_its_session_tells_of_it_too(space):
    assert space.shoot_to_session("s2")
    space.send(G.YOU, "shop/api", Spoken(G.YOU, "shop/api", "own"))
    assert [(g.a, g.b, g.kind) for g in space.flows.going] == [(G.YOU, "shop/api", "own")]


def test_yours_comes_from_the_foot_where_there_is_no_dot_for_you(space):
    space.space.nodes.pop(G.YOU, None)
    assert space.shoot_to_session("s2")
    fly(space, 0.45)
    (going,) = space.flows.going
    x, y = going.nose
    assert abs(x - space.width() / 2) < 60 and y > space.view_height() / 2


def test_the_heads_look_out_for_it_and_are_glad_of_it(space):
    """The speaker's pose knows it goes, the listener's that it comes and from where."""
    space.send("shop/lead", "shop/api", Spoken("shop/lead", "shop/api", "done"))
    fly(space, 0.05)
    flow, a, b = space.flows.going[0].flow, space.space.nodes["shop/lead"], space.space.nodes["shop/api"]
    ahead = math.copysign(1, b.x - a.x)
    fly(space, flow.leaves - space.clock.at + 0.05)
    said = space.letters_of("shop/lead", space.clock.at)
    assert 0 <= said.went < 0.1 and said.out[0] * ahead > 0 and space.gaze_of("shop/api", space.clock.at) is None
    fly(space, flow.lands - space.clock.at - 0.2)
    x, _, glad = space.gaze_of("shop/api", space.clock.at)
    assert x * ahead < 0 and glad == 0 and space.letters_of("shop/api", space.clock.at).way[0] * ahead < 0
    fly(space, 0.4)
    assert space.gaze_of("shop/api", space.clock.at)[2] > 0.9


def test_on_a_small_map_a_body_is_smaller(space):
    sides = []
    for zoom in (1.0, 0.45):
        space.flows.clear()
        space.cam.s = space.aim.s = zoom
        space.send("shop/lead", "blog/lead")
        fly(space, 0.02)
        space.fitting, space.cam.s, space.aim.s = False, zoom, zoom
        fly(space, 0.7)
        (going,) = space.flows.going
        sides.append(max(q.side for q in (*going.frame.under, *going.frame.over)))
    assert sides[1] < 0.75 * sides[0]


def test_many_to_and_fro_do_not_keep_the_last_word_long(space):
    for i in range(6):
        a, b = ("shop/lead", "shop/api")[:: 1 if i % 2 else -1]
        space.send(a, b, Spoken(a, b))
    going, begin = list(space.flows.going), space.clock.at
    fly(space, 11)
    assert going[-1].begun and going[-1].start - begin < 10 and all(a.start < b.start for a, b in pairwise(going))


def test_what_waited_while_the_space_was_hidden_is_not_played_late(space):
    for _ in range(3):
        space.send("shop/lead", "shop/api")
    fly(space, 0.1)
    space.clock.at += 600
    fly(space, 0.05)
    assert not space.flows.going


class Scene:
    """A small thing beside the messages, as pixelheads has them."""

    def __init__(self):
        self.stepped, self.drawn, self.moves = 0, [], True

    def step(self, now):
        self.stepped += 1

    def busy(self):
        return self.moves

    def rects(self):
        return [QRect(5, 5, 20, 20)]

    def draw(self, p, now, over):
        self.drawn.append(over)

    def pose(self, key, q, now):
        return replace(q, glad=1.0) if key == "shop/api" else q


def test_a_scene_plays_beside_the_messages(space):
    scene = Scene()
    space.flows.scenes.append(scene)
    assert space.flying(space.clock.at)
    fly(space, 0.1)
    space.grab()
    assert scene.stepped > 3 and set(scene.drawn) == {True, False} and QRect(5, 5, 20, 20) in space.flight_rects()
    q = space.pose_of(space.space.nodes["shop/api"], space.clock.at, 20.0)
    assert space.flows.posed("shop/api", q, space.clock.at).glad == 1.0 and space.flows.posed("shop/ui", q, 0.0) is q
    scene.moves = False
    assert not space.flows.busy()


def picking(space, *names):
    """Pickers that would each always take the same way."""
    asked = []
    space.flows.pickers.clear()
    for name in names:
        space.flows.pickers.append(lambda a, b, said, now, name=name: asked.append(name) or (name, pixelflow.KINDS["answer"]))
    return asked


def test_a_special_way_is_taken_once_at_a_time_and_not_again_soon(space):
    asked = picking(space, "one", "two")

    def say(a="shop/lead", b="shop/api"):
        space.send(a, b, Spoken(a, b))
        return space.flows.going[-1]

    first = say()
    assert first.special == "one" and first.how is pixelflow.KINDS["answer"]
    assert say("shop/api", "shop/lead").special == ""  # the way is taken, whichever way it goes
    assert say("shop/ui", "blog/lead").special == "two"  # others have theirs, another one
    fly(space, 8)
    assert say().special == "" and len(asked) == 8  # each hears of every message
    fly(space, flowing.ANYWHERE)
    assert say().special == "two" and say("shop/ui", "blog/lead").special == "one"  # each new to these two
    fly(space, flowing.ANYWHERE)
    assert say().special == ""
    fly(space, flowing.AGAIN)
    assert say().special == "one"


def test_what_shows_how_things_stand_comes_each_time(space):
    picking(space, "one")
    space.flows.telling.add("one")
    for _ in range(3):
        space.send("shop/lead", "shop/api", Spoken("shop/lead", "shop/api"))
        assert space.flows.going[-1].special == "one"
        fly(space, 8)


def test_no_special_way_when_turned_off_or_with_motion_reduced(space):
    picking(space, "one")
    assert flowing.specials_on() and flowing.set_specials(False) and not flowing.specials_on()
    space.send("shop/lead", "shop/api", Spoken("shop/lead", "shop/api"))
    assert flowing.set_specials(True) and space.flows.going[-1].special == ""
    space.mode = "calm"
    space.send("shop/lead", "shop/ui", Spoken("shop/lead", "shop/ui"))
    assert space.flows.going[-1].special == ""


def test_a_word_to_all_goes_the_same_special_way_to_each(space):
    asked, to = picking(space, "one"), ["shop/api", "shop/ui", "blog/lead"]
    for nth, b in enumerate(to):
        space.send("shop/lead", b, Spoken("shop/lead", b, "all", 0.5, len(to), nth))
    assert [g.special for g in space.flows.going] == ["one"] * 3 and asked == ["one"]
