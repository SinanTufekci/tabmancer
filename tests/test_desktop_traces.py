"""What a message leaves on its way (traces): squares that crumble from its sender's end on, and then nothing."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from tabmancer.desktop import flowing, look, traces
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.pixelpictures import full_at, whole
from tabmancer.desktop.spacemessages import Spoken
from tabmancer.desktop.teamgraph import YOU

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def space(qapp, monkeypatch):
    monkeypatch.setattr(flowing, "specials_on", lambda: False)  # each goes plainly; what the special ones leave is told below
    clock = Clock()
    space = G.GraphSpace(clock)
    space.clock = clock
    space.resize(900, 560)
    space.show()
    space.set_members([G.Member("shop", "lead", True, "working", session="s1"),
                       *(G.Member("shop", name, state="working", session=name) for name in ("api", "ui")),
                       G.Member("blog", "lead", True, "working", session="b1"), G.Member("blog", "post", state="working", session="b2")], {})
    fly(space, 8)
    yield space
    space.close()
    space.deleteLater()


def fly(space, seconds):
    end = space.clock.at + seconds
    while space.clock.at < end - 1e-9:
        space.clock.at += 1 / 60
        space.on_frame()


def laid(space):
    return next(scene for scene in space.flows.scenes if isinstance(scene, traces.Traces))


def say(space, a="shop/lead", b="blog/lead", kind="plain"):
    space.send(a, b, Spoken(a, b, kind, 0.4, 1, 0))


def there(space):
    """The squares seen now, by how far along the way each lies."""
    out = []
    for trace in laid(space).traces:
        now = space.clock.at
        out += [q.share for q in trace.laid if q.at < now < q.goes + traces.GOES]
    return out


@pytest.mark.parametrize("a, b", [("shop/lead", "blog/lead"), ("shop/api", "blog/post"), ("shop/api", "shop/ui")])
def test_a_message_between_teams_and_between_two_of_one_lays_squares_and_all_are_gone(space, a, b):
    say(space, a, b)
    most, end = 0, space.clock.at + 12
    while space.clock.at < end and (space.flows.busy() or not most):
        fly(space, 0.1)
        most = max(most, len(there(space)))
    assert most > 5
    assert not laid(space).traces and not space.flows.busy() and not laid(space).rects()


def test_they_crumble_from_the_senders_end_on_and_are_gone_some_three_seconds_later(space):
    say(space)
    first = last = None
    while (going := space.flows.going) and going[0].flow is None:
        fly(space, 1 / 60)
    while space.flows.going:
        fly(space, 1 / 60)
        if (seen := there(space)) and first is None:
            first = sum(seen) / len(seen)
    landed = space.clock.at
    while laid(space).traces:
        if seen := there(space):
            last = sum(seen) / len(seen)
        fly(space, 1 / 60)
    assert first < 0.3 and last > 0.7
    assert 1.5 < space.clock.at - landed < 4


def test_nothing_of_it_is_in_the_still_picture_and_no_frame_comes_after(space):
    say(space)
    fly(space, 1.5)
    space.grab()
    kept = space.cache
    assert kept is not None and laid(space).busy() and there(space)
    fly(space, 0.5)
    space.grab()
    assert space.cache is kept
    fly(space, 10)
    assert not laid(space).busy() and not space.flows.busy()


@pytest.mark.parametrize("a, b", [("shop/lead", "shop/api"), ("shop/api", "shop/lead"), (YOU, "shop/api")])
def test_none_where_a_line_stands_anyway_and_none_of_yours(space, a, b):
    say(space, a, b)
    for _ in range(40):
        fly(space, 0.1)
        assert not laid(space).traces


def test_none_between_two_tied_by_hand(space):
    space.tie("shop/api", "blog/post", "rel")
    say(space, "shop/api", "blog/post")
    fly(space, 1.5)
    assert not laid(space).traces


@pytest.mark.parametrize("special, some", [("bridge", False), ("cells", False), ("seeds", False), ("wakes", True)])
def test_one_with_pieces_of_its_own_lays_none(space, special, some):
    say(space)
    space.flows.going[0].special = special
    fly(space, 1)
    assert bool(laid(space).traces) is some


def test_with_motion_reduced_nothing_is_left(space):
    space.set_motion("calm")
    say(space)
    assert space.flows.going and space.flows.going[0].flow.still
    space.grab()
    assert not laid(space).traces and not laid(space).busy()


def test_turning_motion_off_takes_away_what_lies(space):
    say(space)
    fly(space, 1.5)
    assert laid(space).traces
    space.set_motion("off")
    space.grab()
    assert not laid(space).traces and not space.flows.busy()


def test_a_message_whose_listener_closed_lays_no_more(space):
    say(space)
    fly(space, 1.4)
    trace = laid(space).traces[0]
    whole_way = len(trace.laid)
    space.space.nodes["blog/lead"].gone = stopped = space.clock.at
    fly(space, 0.1)
    assert 0 < len(trace.laid) < whole_way and all(q.at <= stopped + 1 / 30 for q in trace.laid)
    assert trace.squares(space.clock.at, laid(space).stage)  # those that lie stay for their time
    fly(space, 4)
    assert not laid(space).traces


def test_every_square_is_inside_what_is_drawn_anew(space):
    say(space)
    seen = 0
    for _ in range(80):
        fly(space, 0.05)
        rects = laid(space).rects()
        for trace in laid(space).traces:
            for q in trace.squares(space.clock.at, laid(space).stage):
                seen += 1
                assert any(r.left() <= q.x - q.side / 2 and q.x + q.side / 2 <= r.right() + 1 and r.top() <= q.y - q.side / 2
                           and q.y + q.side / 2 <= r.bottom() + 1 for r in rects)
    assert seen > 200


@pytest.mark.parametrize("ratio", [1.0, 1.25, 1.5, 2.0])
def test_a_whole_one_is_whole_pixels_of_the_screen(space, monkeypatch, ratio):
    say(space)
    monkeypatch.setattr(space, "devicePixelRatioF", lambda: ratio)
    fly(space, 1.6)
    trace, sides = laid(space).traces[0], set()
    for q in trace.squares(space.clock.at, laid(space).stage):
        sides.add(round(q.side * ratio, 4))
    full = full_at(ratio, laid(space).stage.scale) * ratio
    assert full == pytest.approx(whole(full)) and max(sides) == pytest.approx(full)


def test_they_go_with_the_map(space):
    say(space)
    fly(space, 1.5)
    trace, stage = laid(space).traces[0], laid(space).stage
    before = list(trace.spots(stage))
    space.cam.x += 40
    space.aim.x += 40
    after = trace.spots(stage)
    moved = {round(b[0] - a[0], 3) for a, b in zip(before, after, strict=True)}
    assert len(moved) == 1 and moved != {0.0}
