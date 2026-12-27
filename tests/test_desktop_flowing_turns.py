"""Messages as bodies of squares (flowing), what the eye would stumble over: an answer before its question, a word to all
that leaves in pieces, one that vanishes in the middle of its way or never shows, and a body the map is dragged from under."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from tabmancer.desktop import flowing, look
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.spacemessages import Spoken

look.fonts_for_offscreen()

LEAD, API, UI, BLOG = "shop/lead", "shop/api", "shop/ui", "blog/lead"


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def space(monkeypatch):
    app = QApplication.instance() or QApplication(["tabmancer-tests"])
    monkeypatch.setenv("TABMANCER_FLOW", "1")
    space = G.GraphSpace(Clock())
    space.resize(900, 560)
    space.show()
    space.set_members([
        G.Member("shop", "lead", True, "idle", session="s1"), G.Member("shop", "api", session="s2"),
        G.Member("shop", "ui", session="s3"), G.Member("blog", "lead", True, "idle", session="b1")])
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


def say(space, a: str, b: str, kind: str = "plain", weight: float = 0.35, many: int = 1, nth: int = 0) -> None:
    space.send(a, b, Spoken(a, b, kind, weight, many, nth))


def to_all(space, *to: str) -> list:
    """A word to all, and its bodies."""
    before = list(space.flows.going)
    for nth, b in enumerate(to):
        say(space, LEAD, b, "all", 0.5, len(to), nth)
    return [g for g in space.flows.going if g not in before]


def squares(going) -> int:
    return len(going.frame.under) + len(going.frame.over)


def test_an_answer_waits_till_its_question_is_heard(space):
    """Both may be new at the same look: a look is seconds apart from the next."""
    say(space, LEAD, API, "question")
    say(space, API, LEAD, "answer")
    question, answer = space.flows.going
    while answer.nose is None:
        fly(space, 0.016)
        assert space.now.at < 120
    assert question.landed or question.flow.heard(space.now.at) > 0.5


def test_to_all_leaves_as_one_where_one_way_is_taken(space):
    say(space, LEAD, UI)
    fly(space, 0.1)
    assert len({g.start for g in to_all(space, API, UI, BLOG)}) == 1


def test_to_all_never_begins_in_the_middle(space):
    """The one before it still flies, and the first it goes to has too many on their way."""
    to_all(space, API, UI)
    fly(space, 0.1)
    for _ in range(flowing.SAME_WAY):
        say(space, LEAD, API)
    fly(space, 0.9)
    now = space.now.at
    assert all(g.start >= now for g in to_all(space, API, UI))


@pytest.mark.parametrize("who", ["lead", "api"])
def test_a_body_does_not_vanish_at_once_when_a_head_closes(space, who):
    """Done, and closed: that is how most sessions end."""
    say(space, LEAD, API, "done", 1.0)
    fly(space, 1.1)
    (going,) = space.flows.going
    full = squares(going)
    assert full > 60
    space.set_members([m for m in (G.Member("shop", "lead", True, "idle", session="s1"), G.Member("shop", "api", session="s2"),
                                   G.Member("shop", "ui", session="s3")) if m.name != who])
    was = full
    while space.flows.going:
        fly(space, 0.016)
        assert was - squares(going) < full / 2
        was = squares(going)
        assert space.now.at < 200


def test_one_too_many_is_seen_on_its_link(space):
    for _ in range(flowing.SAME_WAY):
        say(space, LEAD, API)
    link = next(link for link in space.space.links.values() if {link.a, link.b} == {LEAD, API})
    fly(space, 0.3)
    say(space, LEAD, API, "trouble")
    assert link.lit_at == space.now.at or any(g.kind == "trouble" for g in space.flows.going)


def test_a_body_stays_on_the_map_that_is_dragged(space):
    """The mouse moves the map and asks for a picture between two frames."""
    say(space, LEAD, API)
    fly(space, 1.0)
    (going,) = space.flows.going
    was = going.frame.boxes[0][0]
    for cam in (space.cam, space.aim):
        cam.x -= 30 / space.cam.s
    space.cache = None
    space.grab()
    assert going.frame.boxes[0][0] - was == pytest.approx(30, abs=0.5)
