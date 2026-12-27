"""Messages that go in a special way (pixelway), in the Space itself: that they stay rare and end, whatever is said and
whoever closes, and that no square of theirs is left behind or lies on the listener's face."""

import importlib
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import flowing, look, pixelway
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.spacemessages import Spoken

look.fonts_for_offscreen()

LEAD, API, UI, BLOG = "shop/lead", "shop/api", "shop/ui", "blog/lead"
MEMBERS = [G.Member("shop", "lead", True, "idle", session="s1"), G.Member("shop", "api", session="s2"),
           G.Member("shop", "ui", session="s3"), G.Member("blog", "lead", True, "idle", session="b1")]
# What is said for each of them to come: the last of these is the special one.
SAID = {"done.flag": [("done", {})], "done.cup": [("done", {"kept": True})], "report.train": [("report", {"weight": 1.0})],
        "answer.puzzle": [("answer", {"fits": True})], "plain.snake": [("plain", {"weight": 0.1})] * pixelway.IN_A_ROW,
        "trouble.vermin": [("trouble", {})], "handover.box": [("handover", {})]}


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def space(monkeypatch):
    app = QApplication.instance() or QApplication(["tabmancer-tests"])
    monkeypatch.setenv("TABMANCER_FLOW", "1")
    monkeypatch.setattr(flowing, "specials_on", lambda: True)
    space = G.GraphSpace(Clock())
    space.resize(900, 560)
    space.show()
    space.set_members(MEMBERS)
    fly(space, 60, till_still=True)
    yield space
    space.close()
    space.deleteLater()
    del app


def fly(space, seconds: float, till_still: bool = False) -> None:
    end = space.now.at + seconds
    while space.now.at < end and not (till_still and not space.frames.isActive()):
        space.now.at += 0.016
        space.on_frame()


def later(space, seconds: float) -> None:
    """So much later, without a frame for each moment nothing moves in."""
    fly(space, 30, till_still=True)
    assert not space.flows.going
    space.now.at += seconds


def say(space, a: str, b: str, kind: str = "plain", weight: float = 0.35, **more):
    """The message on its way, if it found room."""
    before = list(space.flows.going)
    space.send(a, b, Spoken(a, b, kind, weight, **more))
    return next((g for g in space.flows.going if g not in before), None)


def special(space, name: str, a: str = API, b: str = LEAD):
    """One that goes that way, just said."""
    if name == "plain.rally":
        for one, other in ((b, a), (a, b), (b, a)):
            say(space, one, other)
            fly(space, 12)
        g = say(space, a, b)
    else:
        for kind, more in SAID[name]:
            fly(space, 12)
            g = say(space, a, b, kind, **{"weight": 0.35, **more})
    assert g.special == name
    return g


@pytest.mark.parametrize("name", pixelway.SPECIALS)
@pytest.mark.parametrize("a, b", [(API, LEAD), (LEAD, API), (UI, BLOG)])
def test_what_is_drawn_lies_in_what_is_drawn_anew_and_all_of_it_goes(space, name, a, b):
    """A square outside of it stays on the screen as a speck."""
    g = special(space, name, a, b)
    seen, began = 0, space.now.at
    while g in space.flows.going:
        fly(space, 0.016)
        boxes = g.frame.boxes
        for q in (*g.frame.under, *g.frame.over):
            half = q.side / 2
            assert any(left <= q.x - half + 1 and q.x + half - 1 <= right and top <= q.y - half + 1 and q.y + half - 1 <= bottom
                       for left, top, right, bottom in boxes)
            seen += 1
        assert space.now.at - began < 12
    assert seen > 1000


@pytest.mark.parametrize("name", pixelway.SPECIALS)
@pytest.mark.parametrize("a, b", [(API, LEAD), (LEAD, API)])
def test_the_listeners_eyes_are_never_covered(space, name, a, b):
    g = special(space, name, a, b)
    most = 0
    while g in space.flows.going:
        fly(space, 0.016)
        n = space.space.nodes[b]
        at, r = space.to_screen(n.x, n.y), n.radius * space.cam.s
        assert isinstance(at, QPointF)
        most = max(most, sum(abs(q.x - at.x()) < 0.6 * r and abs(q.y - at.y()) < 0.35 * r for q in g.frame.over))
    assert most == 0


@pytest.mark.parametrize("name", pixelway.SPECIALS)
@pytest.mark.parametrize("gone", [API, LEAD])
def test_one_that_closes_meanwhile_leaves_nothing_behind(space, name, gone):
    for wait in (0.05, 0.8, 1.9):
        space.set_members(MEMBERS)
        fly(space, pixelway.MINUTE)
        space.flows.gone.clear()  # as after flowing.AGAIN
        space.flows.seen_last.clear()
        g = special(space, name)
        fly(space, wait)
        space.set_members([m for m in MEMBERS if m.key != gone])
        began = space.now.at
        while g in space.flows.going:
            fly(space, 0.016)
            assert not space.grab().isNull()
            assert space.now.at - began < 12
        assert not space.flows.going


def test_whatever_is_said_specials_stay_apart_and_all_ends(space):
    rng, heads = random.Random(5), [LEAD, API, UI, BLOG]
    kinds = ["plain"] * 4 + ["done", "report", "answer", "question", "trouble", "handover"]
    began: dict[tuple[frozenset, str], float] = {}
    last: dict[str, float] = {}
    seen = set()
    for _ in range(300):
        a, b = rng.sample(heads, 2)
        g = say(space, a, b, rng.choice(kinds), rng.choice([0.1, 0.35, 0.9]), kept=rng.random() < 0.3, fits=rng.random() < 0.5)
        now, pair = space.now.at, frozenset((a, b))
        assert sum(bool(o.special) for o in space.flows.going if {o.a, o.b} == pair) <= 1
        if g is not None and g.special:
            assert g.special.startswith(g.kind + ".") and now - began.get((pair, g.special), -1e9) >= flowing.AGAIN
            assert now - last.get(g.special, -1e9) >= flowing.ANYWHERE
            began[pair, g.special] = last[g.special] = now
            seen.add(g.special)
        if rng.random() < 0.12:
            later(space, 400)
        else:
            fly(space, rng.choice([0.0, 0.3, 2.0, 5.0]))
    assert {"done.flag", "done.cup", "report.train", "answer.puzzle", "trouble.vermin", "handover.box"} <= seen
    fly(space, 60)
    assert not space.flows.going


def test_yours_and_a_word_to_all_stay_what_they_are(space):
    for _ in range(3):
        assert say(space, G.YOU, API, "done", 0.9, kept=True).special == "own.ring"  # each day's way
        fly(space, 15)
        for nth, b in enumerate((API, UI)):
            assert say(space, LEAD, b, "all", 0.5, many=2, nth=nth).special == ""
        fly(space, 15)


def test_turned_off_the_one_on_its_way_still_arrives(space, monkeypatch):
    g = special(space, "done.flag")
    fly(space, 0.5)
    monkeypatch.setattr(flowing, "specials_on", lambda: False)
    fly(space, 0.5)
    assert g in space.flows.going and g.special == "done.flag" and g.frame.boxes
    fly(space, 10)
    assert g.landed and say(space, API, LEAD, "report", 1.0).special == ""
