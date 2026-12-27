"""Your own messages (pixelown): each day's out of your ring, and those on an occasion: an answer, an OK, thanks, one word
to several. How each goes, what the Space knows it from, and that with motion reduced or special ones off all is plain."""

import importlib
import itertools
import math
import os
from datetime import datetime

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from tabmancer.desktop import flowing, look, pixelown
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import pixelflow as pf
from tabmancer.desktop import pixelpictures as pp
from tabmancer.desktop.pixelheads import Known
from tabmancer.desktop.spacemessages import Spoken, together, yours

look.fonts_for_offscreen()
A, R = (100.0, 200.0), (11.0, 14.0)
ENDS = [(330.0, 120.0), (-190.0, 260.0), (112.0, 420.0), (130.0, -80.0), (180.0, 230.0)]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def own(name, b=ENDS[0], **more):
    way = [(A[0] + (b[0] - A[0]) * i / 40, A[1] + (b[1] - A[1]) * i / 40) for i in range(41)]
    return pf.Flow("own", way, R, ("#c9b38a", "#7aa2f7"), 0.0, own=True, how=pixelown.OWN[name], **more)


def squares(f, t, **more):
    frame = f.frame(t, **more)
    return [*frame.under, *frame.over]


@pytest.mark.parametrize("name", pixelown.OWN)
@pytest.mark.parametrize("b", ENDS)
def test_it_ends_with_the_listener_and_nothing_pops(name, b):
    f = own(name, b)
    assert not squares(f, f.end + 0.01) and f.lands < f.end < 7
    assert all(math.dist((q.x, q.y), b) < 130 for q in squares(f, f.end - 0.12))
    was = most = 0.0
    for i in range(1, math.ceil(f.end * 60)):
        size = sum(q.side**2 for q in squares(f, i / 60))
        most, was = max(most, abs(size - was)), size
    assert most < 700  # square pixels in a frame


@pytest.mark.parametrize("name", pixelown.OWN)
def test_on_a_small_map_it_is_smaller(name):
    f, small = own(name), own(name, scale=2 / 3)
    t = 0.6 * f.end
    assert max(q.side for q in squares(small, t, size=2 / 3)) < 0.8 * max(q.side for q in squares(f, t))


def test_your_ring_comes_apart_and_is_whole_again():
    f = own("own.ring")
    whole, middle = pixelown.ring_of([f], A, 11.0, 0.01)
    assert len(whole) == pixelown.PIECES and middle == pytest.approx(1.0, abs=0.05)
    assert all(math.dist((q.x, q.y), A) == pytest.approx(11.0, abs=0.3) for q in whole)
    counts = [len(pixelown.ring_of([f], A, 11.0, i / 60)[0]) for i in range(math.ceil(f.end * 60)) if pixelown.apart(f, i / 60)]
    gone = counts.index(0)
    assert counts[:gone] == sorted(counts[:gone], reverse=True) and counts[-1] == pixelown.PIECES
    assert counts[gone:] == sorted(counts[gone:])
    assert not pixelown.apart(f, f.end) and not pixelown.apart(own("own.thanks"), 0.5)


def test_the_mark_is_there_till_the_answer_and_then_a_tick():
    f = own("own.answer")
    assert f.lands == f.bodies[0].out + f.waits[0][0] and f.taken > f.lands
    x, y = ENDS[0][0], ENDS[0][1] - R[1] - pf.HAT
    orange = [q for q in squares(f, f.lands - 0.6) if q.ink.saturation() > 120]
    assert len(orange) == 10 and all(math.dist((q.x, q.y), (x, y - 9)) < 16 for q in orange)
    tick = squares(f, f.lands + 1.2)
    assert len(tick) == 14 and all(abs(q.x - x) < 14 and y - 32 < q.y < y + 4 for q in tick)


def test_over_a_bubble_the_mark_comes_out_of_it_and_the_tick_drops_in():
    f = own("own.answer", mark=(30.0, -40.0))
    x, y = ENDS[0][0] + 30, ENDS[0][1] - 40
    assert not [q for q in squares(f, f.lands - 0.6) if math.dist((q.x, q.y), (x, y)) < 20]
    over, into = ([q for q in squares(f, f.lands + after) if q.ink.saturation() < 60] for after in (0.7, pixelown.DROPS + 0.15))  # the tick alone
    assert max(q.y for q in over) <= y < min(q.y for q in into)


def test_the_bar_goes_up_before_the_message_is_through():
    f = own("own.ok")
    out, (stops, goes) = f.bodies[0].out, f.waits[0]

    def red(t):
        return [q for q in squares(f, t) if q.ink.saturation() > 80 and q.ink.red() > q.ink.green() + 40]

    level, up = red(out + stops - 0.1), red(out + goes + 0.3)
    assert max(q.x for q in level) - min(q.x for q in level) > 12
    assert max(q.x for q in up) - min(q.x for q in up) < 6
    assert max(q.y for q in up) - min(q.y for q in up) > 12 and f.lands > out + goes


def test_one_word_to_several_runs_as_one_to_where_it_opens():
    spot = 240.0, 150.0
    several = [own("own.many" if not i else "own.many.too", b, many=3, mark=(spot[0] - b[0], spot[1] - b[1]))
               for i, b in enumerate([(330.0, 120.0), (320.0, 210.0), (250.0, 60.0)])]
    opens = [f.bodies[0].out + f.waits[0][0] for f in several]
    assert max(opens) - min(opens) < 0.08
    for f, at in zip(several, opens):
        assert math.dist(f.nose(at + 0.02), spot) < 12
        assert max(math.dist(f.nose(t), several[0].nose(t)) for t in (0.6, 0.8)) < 12
    assert len(squares(several[0], opens[0] + 0.4)) > len(squares(several[1], opens[0] + 0.4)) + 10  # the sparks are the first one's


def test_it_opens_clear_of_the_heads():
    heads = [(300.0, 100.0, 15.0), (300.0, 200.0, 15.0), (400.0, 150.0, 15.0), (333.0, 150.0, 17.0)]
    x, y = pixelown.burst_spot((50.0, 150.0), heads)
    assert min(math.dist((x, y), h[:2]) - h[2] for h in heads) > 25 and 200 < x < 340 and y == pytest.approx(150)


# --- which one, and what the Space knows it from ---------------------------------------------------------------------------


def test_which_one_a_message_of_yours_is():
    assert [yours("a", *w).own for w in (("Now the tests",), ("Thank you!",), ("Thank you!", 3, 1), ("",))] == ["", "thanks", "many", ""]
    names = [pixelown.way_of(said, True)[0] for said in (None, yours("a", "go"), yours("a", "thanks"), yours("a", "x", 2, 0), yours("a", "x", 2, 1))]
    assert names == ["own.ring", "own.ring", "own.thanks", "own.many", "own.many.too"]
    assert pixelown.way_of(yours("a", "thanks"), False)[0] == "own.ring"


def test_a_picture_and_a_long_word_are_known_by_what_came_with_them():
    assert [yours("a", *w, **more).own for w, more in (
        (("[Image #3]",), {"picture": True}), (("[Image #1] Thanks!",), {"picture": True}), (("Look", 2, 0), {"picture": True}),
        (("x" * 600,), {}), (("x" * 601,), {}), (("x" * 400,), {"letters": 900}), (("x" * 900,), {"picture": True}))
    ] == ["picture", "thanks", "many", "", "long", "long", "picture"]
    assert yours("a", "x" * 400, letters=2000).weight == yours("a", "x" * 2000).weight > yours("a", "x" * 400).weight


NOON = datetime(2026, 5, 20, 12).timestamp()
API, HOUR = "shop/api", 3600.0


@pytest.mark.parametrize(("wrote", "rests", "words", "way"), [
    (NOON - 24 * HOUR, 0, "Go on", "own.morning"),
    (NOON - 24 * HOUR, 9 * HOUR, "Go on", "own.morning"),  # by morning every one is asleep: the day comes first
    (NOON - 24 * HOUR, 0, "x" * 700, "own.morning"),
    (NOON - 24 * HOUR, 0, "Thanks!", "own.thanks"),
    (NOON - HOUR, 0, "Go on", "own.ring"),
    (NOON - HOUR, 700, "Go on", "own.wake"),
    (NOON - HOUR, 500, "Go on", "own.ring"),
    (NOON - HOUR, 700, "x" * 700, "own.wake"),
    (NOON - HOUR, 0, "x" * 700, "own.long"),
    (0.0, 0, "Go on", "own.morning"),  # never yet
    (0.0, 0, "x" * 700, "own.long"),
    (0.0, 700, "Go on", "own.wake"),
    (None, 0, "Go on", "own.ring"),  # when you last wrote is not known: no guess
])
def test_the_day_and_a_long_sleep_are_known_by_the_space(space, wrote, rests, words, way):
    space.scenes.know(Known(written={} if wrote is None else {API: wrote}, rested={API: NOON - rests} if rests else {}), NOON)
    space.send(G.YOU, API, yours(API, words))
    assert ways(space) == [(API, way)]
    space.flows.clear()
    space.send(G.YOU, API, yours(API, "And this"))
    assert ways(space)[0][1] != "own.morning"  # once a day


def test_what_woke_it_may_be_read_when_it_is_at_work_already(space):
    space.scenes.know(Known(rested={API: NOON - 700}), NOON)
    space.scenes.know(Known(), NOON + 2)
    assert space.scenes.sleeps(API)
    space.clock.at += 15
    assert not space.scenes.sleeps(API)


def test_a_picture_stands_where_there_is_room():
    side = pixelown.side_of
    assert side((300, 200), 14, 600, [], 900) == 1 and side((300, 200), 14, 20, [], 900) == -1
    assert side((300, 200), 14, 600, [(350, 195, 15)], 900) == -1
    assert side((300, 200), 14, 600, [(350, 195, 15), (250, 195, 15)], 900) == 1
    assert side((40, 200), 14, 20, [], 900) == 1


@pytest.mark.parametrize("side", [-1, 1])
def test_the_fingertip_touches_the_head_twice(side):
    f = own("own.wake", mark=(side * 0.9 * R[1], -0.46 * R[1]))
    tip = [min(math.dist((q.x, q.y), ENDS[0]) for q in squares(f, f.lands + s)) for s in (0.7, 0.95, 1.2, 1.4, 1.9)]
    assert max(tip[1], tip[3]) < R[1] + 2 and min(tip[0], tip[2], tip[4]) > R[1] + 3
    hand = squares(f, f.lands + 1.9)
    assert all(side * (q.x - ENDS[0][0]) > 0 and q.y < ENDS[0][1] + 2 for q in hand)  # beside it, clear of its name
    assert max(q.x for q in hand) - min(q.x for q in hand) < 52


def test_the_same_words_to_several_are_one_message():
    out = [yours("a", "stop"), Spoken("x", "y"), yours("b", "stop"), yours("c", "go"), yours("c", "go")]
    got = together(out, {0: "stop", 2: "stop", 3: "go", 4: "go"})
    assert [(s.own, s.many, s.nth) for s in got] == [("many", 2, 0), ("", 1, 0), ("many", 2, 1), ("", 1, 0), ("", 1, 0)]


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def members(state="working", asks=""):
    return [G.Member("shop", "lead", True, "idle", session="s1"), G.Member("shop", "api", state=state, session="s2", asks=asks),
            G.Member("shop", "ui", session="s3"), G.Member("", "tidy the notes", session="n1", project="notes")]


@pytest.fixture
def space(qapp):
    clock = Clock()
    space = G.GraphSpace(clock)
    space.resize(900, 560)
    space.show()
    space.set_members(members())
    space.clock = clock
    fly(space, 60, still=True)
    yield space
    space.close()
    space.deleteLater()


def fly(space, seconds, still=False):
    end = space.clock.at + seconds
    while space.clock.at < end and not (still and not space.frames.isActive()):
        space.clock.at += 0.016
        space.on_frame()


def ways(space):
    return [(g.b, g.special) for g in space.flows.going]


def test_sent_from_here_it_goes_by_its_words(space):
    space.shoot_to_session("s2", "Now the tests")
    space.shoot_to_session("s1", "Teşekkürler!")
    assert ways(space) == [("shop/api", "own.ring"), ("shop/lead", "own.thanks")]
    fly(space, 12)
    space.shoot_to_many(["s1", "s2", "n1"], "Stop here")
    assert ways(space) == [("shop/lead", "own.many"), ("shop/api", "own.many.too"), ("/n1", "own.many.too")]
    fly(space, 0.4)
    assert len({g.start for g in space.flows.going}) == 1 and len({g.turn for g in space.flows.going}) == 1
    fly(space, 8)
    assert not space.flows.going


def test_you_are_drawn_in_pieces_only_while_your_ring_is(space):
    space.shoot_to_session("s2", "Now the tests")
    fly(space, 0.5)
    assert G.YOU in space.sprung and space.unwound(space.clock.at)
    space.grab()
    fly(space, 9)
    assert G.YOU not in space.sprung and not space.unwound(space.clock.at)


def asking(space):
    space.set_members(members("asks", "Which colour?"))
    space.redraw()
    space.grab()
    assert space.bubbles["shop/api"].words
    space.set_members(members())


def test_an_answer_is_said_by_its_bubble_from_when_it_is_there(space):
    asking(space)
    asked = space.bubbles["shop/api"].words
    space.answer("shop/api", "answer", "The dark one")
    said = space.answered["shop/api"]
    assert ways(space) == [("shop/api", "own.answer")] and space.user_shots == [] and said.lands == math.inf
    fly(space, 0.3)
    space.grab()
    flow = space.flows.going[0].flow
    assert said.lands == flow.lands + pixelown.DROPS and said.knocked < flow.lands and flow.mark is not None
    fly(space, flow.lands - space.clock.at + 0.4)  # the squares stand over it: it says the question still
    space.grab()
    assert space.bubbles["shop/api"].words == asked
    fly(space, said.lands - space.clock.at + 0.1)
    space.grab()
    assert space.bubbles["shop/api"].words == "The dark one"
    fly(space, 6)
    space.grab()
    assert space.answered == {} and space.bubbles == {}


def test_an_answer_that_is_never_seen_leaves_no_bubble_behind(space):
    asking(space)
    space.answer("shop/api", "answer", "The dark one")
    space.flows.clear()
    fly(space, 4)
    assert space.answered == {}


def test_only_those_on_the_map_share_a_firework(space):
    space.shoot_to_many(["nowhere", "s2", "s2", "n1"], "Stop here")
    assert [special for _, special in ways(space)] == ["own.many", "own.many.too"]
    fly(space, 9)
    space.shoot_to_many(["nowhere", "s2"], "Stop here")
    assert ways(space) == [("shop/api", "own.ring")]


@pytest.mark.parametrize("before", [0.0, 0.3])  # seconds: its way not known yet, or on its way
@pytest.mark.parametrize("then", ["calm", "off", "no specials", "hidden"])
def test_what_is_changed_while_an_answer_is_on_its_way_leaves_no_bubble(space, then, before):
    asking(space)
    space.answer("shop/api", "answer", "The dark one")
    fly(space, before)
    if then == "no specials":
        flowing.set_specials(False)
    elif then == "hidden":
        space.hide()
        fly(space, 20, still=True)
        space.clock.at += 20
        space.show()
    else:
        space.set_motion(then)
    for _ in range(3):  # as the window has it: frames only while it asks for them, and a paint now and then
        fly(space, 20, still=True)
        space.clock.at += 1
        space.grab()
    assert space.answered == {} and space.bubbles == {}


def test_an_ok_lifts_the_bar_and_a_refusal_is_the_cross_still(space):
    space.answer("shop/api", "given")
    space.answer("shop/lead", "refused")
    assert ways(space) == [("shop/api", "own.ok")] and [shot.kind for shot in space.user_shots] == ["refused"]
    fly(space, 8)
    assert not space.flows.going and space.user_shots == []


def test_with_special_ones_off_or_motion_reduced_it_is_as_before(space):
    assert flowing.set_specials(False)
    space.shoot_to_session("s2", "Thanks")
    space.answer("shop/api", "given")
    assert flowing.set_specials(True)
    assert ways(space) == [("shop/api", "own.ring")] and [shot.kind for shot in space.user_shots] == ["given"]
    fly(space, 9)
    space.set_motion("calm")
    space.shoot_to_session("s2", "Thanks")
    assert ways(space) == [("shop/api", "")] and space.flows.going[0].flow.still
    space.answer("shop/api", "answer", "x")
    assert [shot.still for shot in space.user_shots] == [True]


def test_what_is_drawn_anew_holds_all_that_is_drawn(space):
    space.answer("shop/api", "given")
    space.shoot_to_session("s1", "Thanks a lot")
    for _ in range(200):
        fly(space, 0.016)
        boxes = space.flows.rects()
        for g in space.flows.going:
            assert all(any(b.left() - 1 <= q.x <= b.right() + 2 and b.top() - 1 <= q.y <= b.bottom() + 2 for b in boxes)
                       for q in [*g.frame.under, *g.frame.over])


def test_a_way_round_somebody_has_no_corner_and_keeps_its_ends():
    bent = [(0.0, 0.0), (300.0, 0.0), (400.0, 60.0), (700.0, 60.0)]

    def sharpest(spots):
        ways = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b in itertools.pairwise(spots) if math.dist(a, b) > 0.01]
        return max(abs(b - a) for a, b in itertools.pairwise(ways))

    soft = pixelown.rounded(bent)
    assert math.dist(soft[0], bent[0]) < 0.01 and math.dist(soft[-1], bent[-1]) < 0.01
    assert sharpest(pf.Line(bent).rows) > 0.25
    assert sharpest(soft) < 0.08
    assert max(min(math.dist(a, b[:2]) for b in pf.Line(bent).rows) for a in soft) < 14
    assert pixelown.rounded(bent[:2]) == bent[:2]


def test_an_answer_keeps_to_its_line_till_it_is_near():
    f = own("own.answer", mark=(20.0, -40.0))
    path = f.bodies[0].path
    for x, y, *_ in path.rows[round(path.out * pf.HZ) + 4:]:
        if math.dist((x, y), ENDS[1]) > 60 and math.dist((x, y), ENDS[0]) > 120:
            assert min(math.dist((x, y), row[:2]) for row in f.line.rows) < 10


@pytest.mark.parametrize("ratio", [1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 3.0])
@pytest.mark.parametrize("scale", [1.0, 0.8, 2 / 3])
def test_the_squares_of_a_body_are_evenly_apart_on_every_screen(ratio, scale):
    f = own("own.long", scale=scale)
    side = pp.full_at(ratio, scale)
    whole = [q for q in squares(f, 0.45 * f.end, ratio=ratio, size=scale) if q.side == side]
    lefts = sorted({pp.whole(q.x * ratio - side * ratio / 2) for q in whole})
    steps = {b - a for a, b in itertools.pairwise(lefts)}
    cell, wide = pp.cell_at(ratio, scale) * ratio, side * ratio
    assert len(whole) > 100 and min(steps) == round(cell) and not any(step % round(cell) for step in steps)  # a column of parts alone is left out
    assert wide == pytest.approx(cell) if ratio < 2 else cell - 1.01 <= wide <= cell + 0.01  # no lines between them; the finest screens have a thin one
