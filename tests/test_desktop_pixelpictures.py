"""Small pictures out of squares (pixelpictures): neat, on whole pixels, built from below; and the snail of a question
nobody answers (pixelspecials). What messages become on their way: test_desktop_pixelway."""

import json
import math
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


def test_every_picture_is_small_neat_and_whole():
    drawn = json.loads(Path(pp.__file__).with_name("pictures.json").read_text("utf-8"))
    assert drawn.keys() == pp.pictures().keys() and {"flag", "cat", "s-snail", "s-shell"} <= drawn.keys()
    for name, made in drawn.items():
        high, wide = len(made["frames"][0]), len(made["frames"][0][0])
        assert high <= 14 and wide <= (25 if name == "poke" else 16), name  # 48 pixels at most; the hand's squares are finer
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
