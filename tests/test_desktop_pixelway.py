"""Messages that become something small on their way (pixelway): each out of the one head and into the other without a
jump, and what says which one a message is."""

import math
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")

from tabmancer.desktop import pixelflow as pf
from tabmancer.desktop import pixelway as pw
from tabmancer.desktop import reacts
from tabmancer.desktop.poses import Pose
from tabmancer.desktop.spacemessages import Spoken

ONE, TWO = "#c9b38a", "#7aa2f7"
A, R = (100.0, 200.0), (17.0, 14.0)
ENDS = [(330.0, 120.0), (-190.0, 260.0), (112.0, 420.0), (130.0, -80.0), (180.0, 230.0)]


def way(b):
    return [(A[0] + (b[0] - A[0]) * i / 40, A[1] + (b[1] - A[1]) * i / 40) for i in range(41)]


def special(name, b=ENDS[0], **more):
    how = pw.SPECIALS[name]
    return pf.Flow(how.like, way(b), R, (ONE, TWO), 0.0, how=how, **more)


def squares(f, t, **more):
    frame = f.frame(t, **more)
    return [*frame.under, *frame.over]


def test_no_animal_is_yours_and_each_is_a_way_of_its_kind():
    assert not [name for name in pw.SPECIALS if name.startswith("own")]
    assert all(name.startswith(how.like) for name, how in pw.SPECIALS.items())


@pytest.mark.parametrize("name", pw.SPECIALS)
@pytest.mark.parametrize("b", ENDS)
def test_it_ends_with_the_listener_and_nothing_pops(name, b):
    f = special(name, b)
    assert not squares(f, f.end + 0.01) and f.lands < f.end < 8
    late = squares(f, f.end - 0.12)
    assert all(math.dist((q.x, q.y), b) < 130 for q in late)
    was, most = sum(q.side**2 for q in squares(f, 0.0)), 0.0
    for i in range(1, math.ceil(f.end * 60)):
        size = sum(q.side**2 for q in squares(f, i / 60))
        most, was = max(most, abs(size - was)), size
    # Square pixels in a frame, of the 1000 to 1500 a picture has; the torn one's rows are meant to come and go.
    assert most < (2000 if name == "trouble.vermin" else 500)


@pytest.mark.parametrize("name", pw.SPECIALS)
def test_on_a_small_map_it_is_smaller(name):
    f, small = special(name), special(name, scale=2 / 3)
    t = f.start + 0.6 * (f.end - f.start)
    assert max(q.side for q in squares(small, t, size=2 / 3)) < 0.8 * max(q.side for q in squares(f, t))


@pytest.mark.parametrize("name", ["done.flag", "done.cup"])
def test_it_stands_on_the_hat_and_is_with_the_listener_from_then(name):
    f = special(name)
    (form,) = f.forms
    q = squares(f, (form.start + form.rise + form.stop) / 2 + f.bodies[0].out)
    assert max(s.y for s in q) == pytest.approx(ENDS[0][1] - R[1] - 11, abs=3) and len({s.side for s in q}) == 1
    assert f.heard(f.lands - 0.05) == 0 and f.heard(f.lands + 0.5) == 1 and f.end - f.lands > 1.5


def test_a_longer_report_has_more_wagons():
    assert [len([f for f in special("report.train", weight=w).forms if f.pic]) for w in (0.1, 0.5, 1.0)] == [3, 4, 5]
    f = special("report.train", weight=0.5)
    xs = [q.x for q in squares(f, f.bodies[0].out + f.bodies[0].path.out + 1.3)]
    assert max(xs) - min(xs) > 90


def test_the_piece_of_the_question_waits_and_the_answer_fits():
    f = special("answer.puzzle")
    fit = f.waits[1][0] + f.bodies[0].out
    q = squares(f, fit + 0.6)
    high = [s for s in q if s.side == 3]
    assert len(high) > 120 and max(s.x for s in high) - min(s.x for s in high) == pytest.approx(3 * 16, abs=7)  # two pieces, one in the other
    assert f.lands == pytest.approx(fit)


def test_the_bug_comes_out_of_the_tear_in_jerks():
    f = special("trouble.vermin")
    out = f.waits[0][1] + f.bodies[0].out

    def middle(t):
        q = [s for s in squares(f, t) if s.side == 3]
        return sum(s.x for s in q) / len(q)

    went = [abs(middle(out + (i + 1) / 60) - middle(out + i / 60)) for i in range(20, 60)]
    assert sum(d < 0.4 for d in went) > 20 and max(went) > 4  # it stands still, and is a step further at once
    assert len(squares(f, f.waits[0][0] + f.bodies[0].out + 0.4)) > 120  # the picture in pieces


@pytest.mark.parametrize("b", [*ENDS, (150.0, 215.0)])  # the last one: hardly any room between them
def test_the_box_goes_from_the_one_to_the_other_and_the_gear_with_it(b):
    f = special("handover.box", b)
    at, begin = pw._acts(f.waits), f.bodies[0].out
    assert at.push < at.held < at.pull < at.here < at.end < f.end - begin and f.lands == pytest.approx(begin + at.here) and f.passes == pytest.approx(f.lands)

    def middle(t):
        q = squares(f, begin + t)
        return sum(s.x for s in q) / len(q), sum(s.y for s in q) / len(q)

    assert math.dist(middle(at.held + 0.2), ((A[0] + b[0]) / 2, (A[1] + b[1]) / 2)) < 16  # half way both hold it
    assert middle(at.sits + 0.6) == pytest.approx((b[0], b[1] - R[1] - 24), abs=3)  # and it turns over its new owner's hat
    assert not squares(f, begin + at.end + 0.4)


def test_the_two_push_and_pull_and_nod():
    f = special("handover.box", (330.0, 200.0))
    at, begin = pw._acts(f.waits), f.bodies[0].out
    h = reacts.Heard("a", "b", "handover", 1, 0.0, f.leaves, f.leaves, f.lands, f.taken, f.toward, f.whence, special="handover.box")
    h.flow = f

    def held(listener, t):
        q = reacts.Held(Pose())
        pw.handed(q, h, listener, begin + t)
        return q

    assert held(False, at.held).x > 0.3 and abs(held(True, at.push).x) < 0.01  # the one leans into it,
    assert held(True, at.pull).x < -0.2 and held(True, at.sits + 0.3).ly < -0.8  # the other to it, and looks up at what it has
    assert held(False, at.here + 1.3).y > 0.1 and held(True, at.here + 1.42).y > 0.1
    assert all(held(who, at.here + 3.4).x == pytest.approx(0, abs=0.01) for who in (True, False))
    for who in (True, False):
        xs = [held(who, i / 120).x for i in range(round(120 * f.end))]
        assert max(abs(q - p) for p, q in pairwise(xs)) < 0.12


def test_the_ball_goes_to_and_fro():
    f = special("plain.rally")
    path = f.bodies[0].path
    ahead = [path.at(path.out + i / 60)[8] for i in range(round(60 * (path.seconds - path.out - path.into)))]
    turns = [b > a for a, b in pairwise(ahead) if a != b]
    assert sum(a != b for a, b in pairwise(turns)) == 4


def test_the_snake_eats_and_grows():
    f = special("plain.snake")
    out = f.bodies[0].out
    early, late = (len([q for q in squares(f, out + t) if q.side >= 6]) for t in (0.4, 2.2))
    assert early < 7 and late > 12


def test_calm_has_none_of_them():
    for name in pw.SPECIALS:
        f = special(name, still=True)
        assert f.forms == [] and f.end == pf.STILL and squares(f, 0.5)


def said(kind="plain", weight=0.1, **more):
    return Spoken("a", "b", kind, weight, **more)


def test_which_one_a_message_is_by_its_kind():
    talk = pw.Talk()
    asked = [("done", {}, "done.flag"), ("done", {"kept": True}, "done.cup"), ("report", {"weight": 0.9}, "report.train"),
             ("answer", {"fits": True}, "answer.puzzle"), ("answer", {}, ""), ("trouble", {}, "trouble.vermin"), ("question", {}, ""),
             ("handover", {}, "handover.box"), ("all", {}, ""), ("own", {}, "")]
    for i, (kind, more, name) in enumerate(asked):
        assert talk.name("a", f"b{i}", said(kind, **more), 0.0) == name
    assert talk.pick("a", "c", said("done"), 0.0) == ("done.flag", pw.SPECIALS["done.flag"]) and talk.pick("a", "c", said(), 0.0) is None


def test_four_words_between_two_within_a_minute_are_a_rally():
    talk = pw.Talk()
    assert [talk.name(a, b, said(), t) for a, b, t in (("a", "b", 0), ("b", "a", 15), ("a", "b", 30), ("b", "a", 45))] == ["", "", "", "plain.rally"]
    talk = pw.Talk()
    assert not any(talk.name(a, b, said(), t) for a, b, t in (("a", "b", 0), ("b", "a", 30), ("a", "b", 60), ("b", "a", 90)))
    assert "plain.rally" not in [talk.name("a", "c", said(), t) for t in (91, 92, 93, 94)]  # one alone is no rally


def test_the_third_short_one_with_no_word_back_is_a_snake():
    talk = pw.Talk()
    assert [talk.name("a", "b", said(), 100 * t) for t in range(6)] == ["", "", "plain.snake"] * 2
    for t in range(2):
        talk.name("a", "c", said(), t)
    talk.name("c", "a", said(), 200)  # a word back
    assert talk.name("a", "c", said(), 300) == ""
    talk = pw.Talk()
    assert not any(talk.name("a", "b", said(weight=0.1 if t != 2 else 0.8), 100 * t) for t in range(5))  # a long one between
    assert not any(pw.Talk().name("a", "b", said(), 700 * t) for t in range(6))  # so far apart they are not in a row
