"""The scenes at the heads (pixelheads) through a long day made up by chance: messages, mail read and not, limits, questions,
members that close and come back. Whatever comes, nothing breaks, no speck is left, the eyes stay free, and the space rests."""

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

from PySide6.QtWidgets import QApplication

from tabmancer.desktop import flowing, look
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import pixelheads as PH
from tabmancer.desktop.spacemessages import Spoken, Unread

look.fonts_for_offscreen()
AHEAD = 1e6  # of the space's clock, the wall's
KEYS = ["shop/lead", "shop/api", "shop/ui", "shop/docs", "blog/lead", "blog/post"]


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def people(states, closed=()):
    return [G.Member(*key.split("/"), key.endswith("lead"), states[key], session=key) for key in KEYS if key not in closed]


@pytest.fixture
def space(monkeypatch):
    app = QApplication.instance() or QApplication(["tabmancer-tests"])
    monkeypatch.setenv("TABMANCER_FLOW", "1")
    for module in (flowing, PH):
        monkeypatch.setattr(module, "specials_on", lambda: True)
    space = G.GraphSpace(Clock())
    space.resize(900, 560)
    space.show()
    space.set_members(people(dict.fromkeys(KEYS, "working")))
    fly(space, 60, till_still=True)
    know(space)
    yield space
    space.close()
    space.deleteLater()
    del app


def fly(space, seconds: float, till_still: bool = False, each=lambda: None) -> None:
    end = space.now.at + seconds
    while space.now.at < end and not (till_still and not space.frames.isActive()):
        space.now.at += 1 / 30
        space.on_frame()
        each()


def rest(space, most: float = 60) -> None:
    """Till nothing moves, and on to each moment the space wants to be woken at, as its timer does."""
    end = space.now.at + most
    while space.now.at < end:
        fly(space, end - space.now.at, till_still=True)
        at = min((act.next(space.now.at) for act in space.scenes.every()), default=end)
        if at >= end:
            return
        space.now.at = max(space.now.at, at)
        space.on_frame()


def know(space, unread=None, lifts=None, rested=None, asked=None, fresh=()) -> None:
    """Times: of the space's clock."""
    def wall(times):
        return {key: at + AHEAD for key, at in (times or {}).items()}

    space.scenes.know(PH.Known(unread or {}, wall(lifts), wall(rested), wall(asked), frozenset(fresh)), space.now.at + AHEAD)


def letters(space, n: int, sender: str = "shop/lead") -> list[Unread]:
    return [Unread((sender, str(k), 1.0), sender, 0.4, space.now.at + AHEAD) for k in range(n)]


def looked_at(space) -> None:
    """No square on open eyes, and none of a scene that moves outside of what is drawn anew."""
    for act in space.scenes.every():
        shown = space.scenes.shown(act, space.now.at)
        for key in act.keys:
            n = space.space.nodes.get(key)
            if n is None or n.gone is not None:
                continue
            at, r = space.to_screen(n.x, n.y), n.radius * space.cam.s
            assert not [q for q in shown.over if abs(q.x - at.x()) < 0.5 * r and abs(q.y - at.y()) < 0.25 * r], (type(act).__name__, key)
        if act.end < math.inf and not act.moves(space.now.at):
            assert act.next(space.now.at) <= act.end, type(act).__name__  # else it stands there till something else moves
        box = shown.box()
        for q in (*shown.under, *shown.over):
            assert box is not None and box.contains(round(q.x), round(q.y))


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_long_day_breaks_nothing_and_leaves_nothing(space, seed):
    rng = random.Random(seed)
    states, closed = dict.fromkeys(KEYS, "working"), set()
    unread: dict[str, list[Unread]] = {}
    lifts: dict[str, float] = {}
    rested: dict[str, float] = {}
    asked: dict[tuple[str, str], float] = {}
    seen, count = set(), 0
    for _ in range(200):
        a, b = rng.sample(KEYS, 2)
        what = rng.random()
        if rng.random() < 0.1:
            space.now.at += 200  # nobody looked for a while
        now = space.now.at
        if what < 0.12:  # one closes, or is back
            closed ^= {b}
            space.set_members(people(states, closed))
        elif what < 0.3:  # one stops, rests, works again
            states[b] = rng.choice(["working", "idle", "stopped", "needs", "asks"])
            space.set_members(people(states, closed))
            lifts.pop(b, None)
            rested.pop(b, None)
            if states[b] == "stopped":
                lifts[b] = now + rng.choice([20, 90, 400])
            if states[b] == "idle":
                rested[b] = now - rng.choice([5, 2000])
        elif what < 0.45:  # it reads
            unread.pop(b, None)
        elif a not in closed and b not in closed:
            kind = rng.choice(["plain", "question", "answer", "done"])
            if states[b] != "idle":
                count += 1
                unread.setdefault(b, []).append(Unread((a, str(count), 1.0), a, 0.4, now + AHEAD))
            if kind == "question":
                asked[a, b] = now - rng.choice([0, 100, 900])
            asked.pop((b, a), None)
            know(space, unread, lifts, rested, asked, fresh=("blog",) if rng.random() < 0.3 else ())
            to = [key for key in KEYS if key.split("/")[0] == a.split("/")[0] and key != a and key not in closed] if rng.random() < 0.2 else [b]
            for nth, one in enumerate(to):
                space.send(a, one, Spoken(a, one, "all" if len(to) > 1 else kind, 0.4, len(to), nth))
        know(space, {k: v for k, v in unread.items() if k not in closed}, {k: t for k, t in lifts.items() if t > space.now.at}, rested, asked)
        seen |= {type(act).__name__ for act in space.scenes.every()} | {g.special for g in space.flows.going}
        fly(space, rng.choice([0.1, 1.0, 4.0, 12.0]), each=lambda: looked_at(space))
        seen |= {type(act).__name__ for act in space.scenes.every()}
        assert not space.grab().isNull()
    assert len(seen & {"Stack", "Wake", "Crawl", "Glass", "Bridge", "Cells", "Flower"}) >= 4, seen
    know(space)
    rest(space)
    assert not space.flows.going and not list(space.scenes.every())


def test_what_only_stands_costs_no_frames(space):
    """Mail that waits, a question that is owed, sand that runs: hours of it, with nobody looking."""
    now = space.now.at
    know(space, {"shop/api": letters(space, 3)}, asked={("shop/lead", "shop/ui"): now - 200})
    fly(space, 20, till_still=True)
    assert not space.frames.isActive() and {type(act).__name__ for act in space.scenes.every()} == {"Stack", "Crawl"}


@pytest.mark.parametrize("n", [1, 5, 6, 40])
def test_a_stack_tells_how_many_wait(space, n):
    know(space, {"shop/api": letters(space, n)})
    fly(space, 10, till_still=True)
    (stack,) = space.scenes.every()
    assert len(stack.lying()) == min(n, PH.MOST) or n > PH.MOST
    looked_at(space)
    know(space)
    rest(space)
    assert not list(space.scenes.every())


def test_all_that_waits_is_gone_when_its_head_closes(space):
    now = space.now.at
    know(space, {"shop/api": letters(space, 3), "shop/docs": letters(space, 2)}, {"shop/docs": now + 500}, asked={("shop/lead", "shop/api"): now - 200})
    fly(space, 10)
    assert len(list(space.scenes.every())) == 3
    space.set_members(people(dict.fromkeys(KEYS, "working"), {"shop/api", "shop/docs"}))
    know(space)
    rest(space)
    assert not list(space.scenes.every()) and not space.frames.isActive()


@pytest.mark.parametrize("waited", [200, 1500])
def test_a_question_that_is_taken_back_takes_its_snail_along(space, waited):
    """Its answer came where nobody saw it, or the one who asked is content: within a second or two it is gone."""
    asked = {("shop/lead", "shop/api"): space.now.at}
    space.now.at += waited
    know(space, asked=asked)
    rest(space, 10)
    assert len(list(space.scenes.every())) == 1
    know(space)
    rest(space, 2)
    assert not list(space.scenes.every())
