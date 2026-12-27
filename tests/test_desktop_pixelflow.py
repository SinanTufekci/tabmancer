"""Messages as bodies of squares (pixelflow): from one head into the other, without a jump, on whole pixels."""

import math
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter

from tabmancer.desktop import pixelflow as pf

ONE, TWO = "#c9b38a", "#7aa2f7"
A, B, R = (100.0, 200.0), (330.0, 120.0), (17.0, 14.0)


def flow(kind="plain", b=B, start=0.0, colours=(ONE, TWO), **more):
    way = [(A[0] + (b[0] - A[0]) * i / 40, A[1] + (b[1] - A[1]) * i / 40) for i in range(41)]
    return pf.Flow(kind, way, R, colours, start, **more)


def squares(frame):
    return [*frame.under, *frame.over]


def moments(f, step=1 / 60):
    return [f.start + i * step for i in range(math.ceil((f.end - f.start) / step) + 1)]


def every(**more):
    return [flow(kind, own=kind == "own", **more) for kind in pf.KINDS]


def test_every_kind_leaves_and_arrives_by_a_way_there_is():
    for how in pf.KINDS.values():
        assert how.leave in pf.LEAVES and how.arrive in pf.ARRIVALS
    assert flow("no such kind").kind == "plain"


@pytest.mark.parametrize("b", [B, (110, 420), (60, 190), (100, 60), (-500, 260), (130, 215)])
def test_it_comes_out_of_the_one_and_goes_into_the_other(b):
    """Near and far, upright and to the left; the last two heads all but touch."""
    for f in every(b=b):
        rows = f.bodies[0].path.rows
        assert math.dist(rows[0][:2], A) < 1 and math.dist(rows[-1][:2], b) < 1
        assert not squares(f.frame(f.start)) and not squares(f.frame(f.end))
        assert any(squares(f.frame(t)) for t in moments(f))


def test_nothing_jumps():
    for f in every():
        rows = f.bodies[0].path.rows
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(rows)]
        assert max(math.hypot(*s) for s in steps) < 11  # pixels in a sixtieth
        if f.kind != "trouble":  # which trembles
            assert max(math.dist(a, b) for a, b in pairwise(steps)) < 2.5  # a loop's own turning is 2
        counts = [len(squares(f.frame(t))) for t in moments(f)]
        assert max(abs(a - b) for a, b in pairwise(counts)) <= max(40, 0.35 * max(counts))


def test_a_moment_is_the_same_whenever_it_is_asked_for():
    f, g = flow("question", start=5.0), flow("question", start=5.0)
    for t in moments(g):
        g.frame(t)
    assert squares(f.frame(6.7)) == squares(g.frame(6.7))
    assert f.frame(6.7) is f.frame(6.7)  # and is worked out once


def test_the_box_holds_every_square():
    for f in every():
        for t in moments(f, 0.1):
            frame = f.frame(t)
            if frame.box is None:
                assert not squares(frame)
                continue
            left, top, right, bottom = frame.box
            for x, y, side, _ in squares(frame):
                assert left < x - side / 2 and x + side / 2 < right and top < y - side / 2 and y + side / 2 < bottom


def test_it_comes_into_the_listeners_colour_and_yours_stays_cream():
    def near(ink, colour):
        c = QColor(colour)
        return abs(ink.hslHueF() - c.hslHueF()) < 0.06

    f = flow(letters=20)
    first, last = f.frame(0.8), f.frame(f.end - 0.45)
    assert all(near(q.ink, ONE) for q in squares(first)) and all(near(q.ink, TWO) for q in squares(last))
    mine = flow(own=True)
    assert mine.kind == "own"
    for t in moments(mine, 0.2):
        assert all(near(q.ink, pf.CREAM) or q.ink.lightness() > 225 for q in squares(mine.frame(t)))


def test_long_words_are_a_longer_body_and_a_report_has_several():
    assert flow(letters=200).bodies[0].lasts > flow(letters=5).bodies[0].lasts
    assert [len(flow("report", letters=n).bodies) for n in (10, 80, 400)] == [3, 4, 5]


def test_what_goes_round_a_head_leaves_its_eyes_free():
    """Before the head only at its lower rim, behind it else; what bursts open is over it."""
    for kind, whose, middle in (("question", 1, B), ("own", 0, A), ("own", 1, B), ("all", 0, A)):
        f = flow(kind, own=kind == "own")
        for t in moments(f, 0.05):
            for q in f.frame(t).over:
                if math.dist((q.x, q.y), middle) < R[whose] * 0.8:
                    assert q.y > middle[1] - 3, (kind, t)


def test_how_much_was_told_and_heard():
    for f in every():
        told, heard = [f.told(t) for t in moments(f)], [f.heard(t) for t in moments(f)]
        assert told == sorted(told) and heard == sorted(heard)
        assert (told[0], heard[0], told[-1], heard[-1]) == (0, 0, 1, 1)
        assert all(a >= b for a, b in zip(told, heard))
        assert f.nose(f.start) is None and f.nose(f.end) is None
        assert math.dist(f.nose(f.start + f.bodies[0].out + 0.02), A) < R[0]


def test_with_motion_reduced_it_is_one_still_body_in_the_middle():
    f = flow("own", own=True, still=True)
    first = squares(f.frame(0.0))
    assert first and first == squares(f.frame(1.0)) == squares(f.frame(pf.STILL - 0.01))
    assert not squares(f.frame(pf.STILL)) and f.end == pf.STILL
    x = sum(q.x for q in first) / len(first)
    assert abs(x - (A[0] + B[0]) / 2) < 25
    assert f.nose(0.5) is None and f.told(0.5) == f.heard(0.5) == 1


def test_it_goes_along_with_the_map_and_with_a_dragged_head():
    f = flow()
    t = 1.4
    nose = f.nose(t)
    at = squares(f.frame(t))
    aside = squares(f.frame(t, (1.0, 30.0, -12.0)))
    assert [(round(b.x - a.x, 6), round(b.y - a.y, 6)) for a, b in zip(at, aside)] == [(30, -12)] * len(at)
    larger = f.frame(t, (2.0, 0.0, 0.0)).box
    assert larger[0] < 2 * nose[0] < larger[2] and larger[1] < 2 * nose[1] < larger[3]
    end = f.start + f.bodies[0].end - 0.4  # by its end it is all with the head it goes to
    x = [sum(q.x for q in s) / len(s) for s in (squares(f.frame(end)), squares(f.frame(end, pull=((0, 0), (50, 0)))))]
    assert x[1] - x[0] == pytest.approx(50, abs=3)


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0])
def test_a_square_stands_on_whole_pixels_of_the_screen(scale):
    """Also with the screen's scale at 125 % and in a part of the window that begins between two pixels."""
    image = QImage(80, 80, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#000000"))
    image.setDevicePixelRatio(scale)
    p = QPainter(image)
    p.translate(3, 0)  # the camera's: a square's place is the screen's already
    pf.paint(p, [pf.Square(10.3, 12.7, pf.SIDE, QColor("#ffffff"))])
    p.fillRect(QRect(0, 30, 1, 1), QColor("#ff0000"))  # and the painter is as it was
    p.end()
    lit = {(x, y): image.pixelColor(x, y) for x in range(80) for y in range(80) if image.pixelColor(x, y) != QColor("#000000")}
    white = [at for at, ink in lit.items() if ink == QColor("#ffffff")]
    side = round(pf.SIDE * scale)
    assert len(white) == side * side
    xs, ys = [x for x, _ in white], [y for _, y in white]
    assert max(xs) - min(xs) == max(ys) - min(ys) == side - 1
    assert abs((min(xs) + side / 2) / scale - 10.3) <= 0.6 / scale and abs((min(ys) + side / 2) / scale - 12.7) <= 0.6 / scale
    assert any(x >= 3 * scale - 1 for (x, _), ink in lit.items() if ink == QColor("#ff0000"))
