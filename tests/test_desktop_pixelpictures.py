"""Small pictures out of squares (pixelpictures) and what becomes one on its way (pixelspecials): neat, built out of the
body and gone at the end, without a jump."""

import json
import math
from itertools import pairwise
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from tabmancer.desktop import pixelflow as pf
from tabmancer.desktop import pixelpictures as pp
from tabmancer.desktop.pixelspecials import SPECIALS, Snail

ONE, TWO = "#c9b38a", "#7aa2f7"
A, R = (100.0, 200.0), (17.0, 14.0)
ENDS = [(330.0, 120.0), (-190.0, 260.0), (112.0, 420.0), (130.0, -80.0)]


def way(b):
    return [(A[0] + (b[0] - A[0]) * i / 40, A[1] + (b[1] - A[1]) * i / 40) for i in range(41)]


def special(name, b=ENDS[0], **more):
    how = SPECIALS[name]
    return pf.Flow(how.like, way(b), R, (ONE, TWO), 0.0, own=how.like == "own", how=how, **more)


def squares(f, t, ratio=1.0):
    frame = f.frame(t, ratio=ratio)
    return [*frame.under, *frame.over]


def test_every_picture_is_small_neat_and_whole():
    drawn = json.loads(Path(pp.__file__).with_name("pictures.json").read_text("utf-8"))
    assert drawn.keys() == pp.pictures().keys() and {"flag", "cat", "s-snail", "s-shell"} <= drawn.keys()
    for name, made in drawn.items():
        high, wide = len(made["frames"][0]), len(made["frames"][0][0])
        assert high <= 14 and wide <= 16, name  # 48 pixels at most
        for frame in made["frames"]:
            assert [len(row) for row in frame] == [wide] * high and set("".join(frame)) <= set(".01234"), name
        assert 0 <= made["at"][0] < wide and 0 <= made["at"][1] < high, name


@pytest.mark.parametrize("ratio", [1.0, 1.25, 1.5, 2.0])
def test_a_standing_picture_is_its_rows_on_whole_pixels(ratio):
    made = json.loads(Path(pp.__file__).with_name("pictures.json").read_text("utf-8"))["cat"]
    for flip in (False, True):
        got = pp.stamp("cat", 50.3, 70.8, ONE, frame=2, flip=flip, ratio=ratio)
        cell = pp.cell_at(ratio)
        x0, y0 = pp.whole(50.3 * ratio) / ratio, pp.whole(70.8 * ratio) / ratio
        at = {(round((q.x - x0) / cell) * (-1 if flip else 1) + made["at"][0], round((q.y - y0) / cell) + made["at"][1]) for q in got}
        assert at == {(x, y) for y, row in enumerate(made["frames"][2]) for x, c in enumerate(row) if c != "."}
        assert {q.side for q in got} == {cell} and (cell * ratio) == int(cell * ratio)


def test_it_is_built_from_below_and_falls_apart():
    assert pp.stamp("flag", 0, 0, ONE, built=0) == [] == pp.stamp("flag", 0, 0, ONE, fall=1)
    half = pp.stamp("flag", 0, 0, ONE, frame=0, built=0.5, home=lambda i: (0.0, 60.0))
    whole = pp.stamp("flag", 0, 0, ONE, frame=0)
    assert half and sum(q.side for q in half) < sum(q.side for q in whole)
    stands = {(q.x, q.y) for q in whole}
    done = [q for q in half if (q.x, q.y) in stands]
    assert done and min(q.y for q in done) > min(q.y for q in whole)  # its top is not there yet
    fallen = pp.stamp("flag", 0, 0, ONE, frame=0, fall=0.8)
    assert sum(q.side for q in fallen) < sum(q.side for q in whole)


@pytest.mark.parametrize("name", SPECIALS)
@pytest.mark.parametrize("b", ENDS)
def test_a_special_one_begins_in_the_one_head_and_ends_in_the_other(name, b):
    f = special(name, b)
    assert not squares(f, f.end + 0.01) and f.lands < f.end < 8
    first = squares(f, f.start + f.bodies[0].out + 0.05)
    assert first and all(math.dist((q.x, q.y), A) < 3 * R[0] for q in first)
    last = 0.0
    for a, c in pairwise(f.start + i / 60 for i in range(math.ceil(f.end * 60))):
        size, was = sum(q.side**2 for q in squares(f, c)), sum(q.side**2 for q in squares(f, a))
        last = max(last, abs(size - was))
    assert last < 450  # of the 1000 to 1500 square pixels it has: nothing pops up or goes at once


def test_the_flag_stands_on_the_hat_and_the_cat_sits_half_way():
    f = special("done.flag")
    (form,) = f.forms
    t = (form.start + form.rise + form.stop) / 2 + f.bodies[0].out
    q = squares(f, t)
    assert max(s.y for s in q) == pytest.approx(ENDS[0][1] - R[1] - 11, abs=3)  # its foot
    assert min(s.x for s in q) > ENDS[0][0] - 24 and len({s.side for s in q}) == 1
    for b in ENDS[:2]:
        f = special("own.cat", b)
        first = f.bodies[0]
        still = [first.out + t / 20 for t in range(math.ceil(20 * first.path.out), 100) if first.path.at(t / 20)[4] < 0.1]
        xs = [q.x for q in squares(f, still[4])]
        half = A[0] + (b[0] - A[0]) * 0.47
        assert abs(sum(xs) / len(xs) - half) < 14
        head = min(squares(f, still[4]), key=lambda s: s.y)  # it looks the way it goes
        assert (head.x - sum(xs) / len(xs)) * (b[0] - A[0]) > 0


def test_a_picture_goes_along_with_the_map_and_calm_has_none():
    f = special("done.flag")
    t = f.bodies[0].out + f.forms[0].start + 0.8
    here, there = squares(f, t), [*f.frame(t, (1.0, 30.0, -12.0)).under]
    assert [(round(b.x - a.x), round(b.y - a.y)) for a, b in zip(here, there)] == [(30, -12)] * len(here)
    assert special("done.flag", still=True).forms == []


@pytest.mark.parametrize("b", ENDS)
def test_the_snail_walks_a_step_now_and_then_and_the_answer_takes_it_in(b):
    snail = Snail(way(b), R, ONE, 10.0, every=15.0)
    assert snail.squares(9.9) == [] and snail.squares(10.2) and snail.moves(10.2)
    assert not snail.moves(13.0) and snail.squares(13.0) == snail.squares(20.0)  # between two steps it stands
    assert snail.moves(25.7) and snail.squares(25.7) != snail.squares(20.0)
    assert not snail.moves(500.0) and snail.squares(500.0) == snail.squares(900.0)  # it waits by the asker
    how = SPECIALS["answer.fetches"]
    snail.answered(pf.Flow("answer", way(b), R, (ONE, TWO), 60.0, how=how))
    assert 60 < snail.hit < snail.end < 64 and snail.moves(snail.hit)
    x, y = [sum(v) / len(v) for v in zip(*[(q.x, q.y) for q in snail.squares(snail.end)])]
    assert math.dist((x, y), b) < 2 * R[1] and snail.squares(snail.end + 0.01) == []
