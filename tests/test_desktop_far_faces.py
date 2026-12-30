"""Heads seen from far out (graphspace.grown): as large as at 1.0 for a while, then smaller, without moving anybody."""

import importlib
import math
import os
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import faces, look
from tabmancer.desktop import graphspace as G

look.fonts_for_offscreen()
NAMES = ("lead", "api", "ui", "tests", "docs", "perf", "ios", "search")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def space(qapp, monkeypatch):
    monkeypatch.setattr(G, "motion", lambda: "none")
    out = G.GraphSpace(now=lambda: 100.0)
    out.resize(900, 700)
    out.show()
    out.set_members([G.Member("shop", name, name == "lead", "working", "claude", "opus 5.6", session=f"{name}-id", context=0.7,
                              activity="Edit src/app.py") for name in NAMES])
    out.settle()
    out.snap_still()
    yield out
    out.close()
    out.deleteLater()


def seen_from(space, zoom):
    space.fitting = False
    space.zoom_by(zoom / space.aim.s)
    space.snap_still()
    assert space.cam.s == pytest.approx(zoom)


def test_a_head_is_never_larger_than_at_full_size_nor_jumps():
    zooms = [0.2 * 1.005 ** k for k in range(500)]
    seen = [z * G.grown(z) for z in zooms]
    assert all(b >= a - 1e-9 for a, b in pairwise(seen))  # farther out never larger
    assert all(b / a < 1.0051 for a, b in pairwise(seen))  # nowhere faster than the ground: no jump
    for zoom in (0.75, 0.79, 0.9, 1.0):
        assert zoom * G.grown(zoom) == pytest.approx(1.0)
    assert G.grown(1.0) == G.grown(1.4) == 1.0
    assert 2 * G.RADIUS["lead"] * 0.55 * G.grown(0.55) == pytest.approx(30.0, abs=0.5)
    assert G.grown(0.3) == pytest.approx(G.grown(0.55))  # as the ground from there: two never run into each other


def test_the_setting_still_counts_and_no_zoom_moves_or_measures_anybody(space):
    seen_from(space, 1.0)
    lead = space.space.nodes["shop/lead"]
    dots, spots = {n.key: n.dot() for n in space.space.alive()}, {n.key: (n.x, n.y) for n in space.space.alive()}
    under = lead.under
    seen_from(space, 0.6)
    assert lead.radius > lead.full
    lead.measure()
    assert lead.under == pytest.approx(under)
    space.arrange(force=True)
    assert {n.key: n.dot() for n in space.space.alive()} == dots and {n.key: (n.x, n.y) for n in space.space.alive()} == spots
    before = lead.radius
    lead.scale = 1.5
    assert lead.radius == pytest.approx(before * 1.5)


def test_the_fit_reckons_with_the_heads_as_they_are_at_the_zoom_it_tries(space):
    nodes = space.space.alive()
    seen_from(space, 1.0)
    from_near = G.boxes_round(nodes, 0.6)
    seen_from(space, 0.6)
    assert G.boxes_round(nodes, 0.6) == from_near


def test_after_the_view_is_moved_by_the_map_they_are_still_seen_through_it(space):
    space.pan_to_world(10.0, 10.0)
    seen_from(space, 0.8)
    lead = space.space.nodes["shop/lead"]
    assert lead.radius * space.cam.s == pytest.approx(lead.full)


def test_a_press_at_the_rim_of_a_far_head_is_on_it(space):
    seen_from(space, 0.76)
    n = space.space.nodes["shop/lead"]
    at = space.to_screen(n.x, n.y)
    assert space.node_at(QPointF(at.x() + n.full + 2, at.y())) == n.key


def test_the_context_bar_stays_over_a_large_hat(space):
    n = space.space.nodes["shop/lead"]
    for zoom in (1.0, 0.75, 0.55, 0.45):
        seen_from(space, zoom)
        bar = space.bar_box(n, QPointF(0, 0), n.radius)
        assert -bar.bottom() - n.radius >= 15.4 + G.HAT * (n.radius - n.full)  # as far over the hat as at 1.0
        assert -bar.top() < n.over_at(zoom)  # and under the team's name


def test_far_out_the_line_under_a_name_keeps_clear_of_a_hat_but_not_what_needs_you(space):
    upper, lower = space.space.nodes["shop/api"], space.space.nodes["shop/lead"]
    seen_from(space, 0.6)

    def said():
        return [box for n, runs, box, _ in space.word_spots(100.0, [upper], set()) if n is upper and runs[0][3]]

    for n in space.space.alive():  # the rest out of the way
        if n not in (upper, lower):
            n.x += 5000
    lower.x, lower.y = upper.x + 5000, upper.y
    (line,) = said()
    # its lead so near under it that only the hat is on that line
    r = lower.radius * space.cam.s
    lower.x, lower.y = space.to_world(QPointF(line.center().x(), line.bottom() + 1.25 * r))
    at = space.to_screen(lower.x, lower.y)
    assert math.dist(at.toTuple(), (line.center().x(), line.bottom())) > r + 2 and faces.wearing(lower.key, True)
    hat = QRectF(at.x() - 0.5 * r, at.y() - 1.5 * r, r, r)
    assert not any(box.intersects(hat) for box in said())
    upper.state, upper.activity = "needs", "needs your OK"
    assert said()  # whole
