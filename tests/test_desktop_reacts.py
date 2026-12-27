"""What a message does to its two heads (reacts): each kind its own answer, without a jump, and gone again after it."""

import importlib
import os
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Each of the special ways' modules puts its own answers into THEN when it is loaded: all of them, or this file sees only a part.
from tabmancer.desktop import pixelheads, pixelown, pixelway, poses, reacts

WAYS = pixelheads, pixelown, pixelway
AT = reacts.Spot(300.0, 200.0, 14.0)
MOST = {"x": 0.16, "y": 0.2, "tilt": 9.0, "tall": 0.15, "wide": 0.1, "glad": 0.3, "startled": 0.35, "wonder": 0.3, "hat": 0.3}  # in a sixtieth


def heard(kind, x=1.0, **more):
    return reacts.Heard("a", "b", kind, 1, 0.0, 0.4, 0.9, 1.6, 2.2, (x, 0.0), (-x, 0.0), **more)


def film(key, h, state="working", seconds=6.0):
    still = poses.Pose()
    out = []
    for i in range(int(seconds * 60)):
        q = reacts.Held(still)
        now = i / 60
        reacts.react(q, key, state, AT, [h] if key in {"a", "b"} and now < 5.2 else [], now)
        out.append(q.pose())
    return still, out


@pytest.mark.parametrize("kind", reacts.THEN)
@pytest.mark.parametrize("key", ["a", "b"])
@pytest.mark.parametrize("x", [1.0, -1.0])
def test_no_head_jumps_and_each_is_at_rest_again(kind, key, x):
    still, poses_ = film(key, heard(kind, x))
    for one, two in pairwise(poses_):
        for what, most in MOST.items():
            assert abs(getattr(two, what) - getattr(one, what)) < most, what
    assert max(abs(q.tall - 1) + abs(q.x) + abs(q.y) for q in poses_) > 0.1
    last = poses_[int(5.15 * 60)]
    for what in ("x", "y", "tilt", "tall", "hat", "glad", "startled", "wonder"):
        assert abs(getattr(last, what) - getattr(still, what)) < (0.3 if what == "tilt" else 0.05), what


def test_each_kind_is_another():
    """Two names may share one on purpose (each who gets one word to several leaps); no two answers look the same."""
    kinds = {then: kind for kind, then in reacts.THEN.items()}
    films = {kind: tuple(tuple(round(getattr(q, w), 2) for w in MOST) for q in film("b", heard(kind))[1][140:]) for kind in kinds.values()}
    assert len(set(films.values())) == len(films)


def test_one_that_ends_beside_a_head_is_not_taken_in():
    sleeping = film("b", heard("plain", inside=False), state="idle")[1]
    assert all(abs(q.wide - 1) < 1e-6 and q.glad == 0 for q in sleeping)
    assert not any(q.glad for q in film("b", heard("plain", inside=False))[1])


def test_a_special_way_brings_its_own_answer(monkeypatch):
    called = []
    monkeypatch.setitem(reacts.THEN, "plain.odd", lambda q, t, x: called.append("then"))
    monkeypatch.setitem(reacts.ALSO, "plain.odd", lambda q, h, listener, now: called.append(listener))
    film("a", heard("plain", special="plain.odd"))
    film("b", heard("plain", special="plain.odd"))
    assert {*called} == {"then", True, False}


def test_a_special_way_may_have_both_heads_to_itself(monkeypatch):
    called = []
    monkeypatch.setitem(reacts.WHOLE, "plain.odd", lambda q, h, listener, now: called.append(listener))
    h = heard("plain", special="plain.odd", inside=False)
    assert all(q.tall == 1 and q.woken == 0 for key in "ab" for q in film(key, h)[1]) and {*called} == {True, False}
    talk = reacts.Talk()
    talk.all = [h]
    assert [talk.heads(at) for at in (-0.1, 0.1, h.heard + 2.9, h.heard + 3.1)] == [set(), {"a", "b"}, {"a", "b"}, set()]
    assert talk.of("b", 0.1) == [h]
