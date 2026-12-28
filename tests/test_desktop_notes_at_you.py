"""The notes left for you, in the space: each comes as a message of its session, stays beside your ring till you have
dealt with it, and goes back with your answer."""

import importlib
import os
from datetime import datetime, timedelta, timezone

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import inbox
from tabmancer.desktop import flowing, look
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import pixelheads as PH
from tabmancer.desktop import spacemessages as SM
from tabmancer.desktop.teamgraph import YOU

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def people():
    return [G.Member("shop", "lead", True, "waiting", session="s1"),
            *(G.Member("shop", name, state="working", session=name) for name in ("api", "ui", "docs")),
            G.Member("", "cli", state="idle", session="c1")]


@pytest.fixture
def space(qapp, monkeypatch):
    monkeypatch.setattr(PH, "specials_on", lambda: True)
    monkeypatch.setattr(flowing, "specials_on", lambda: True)
    clock = Clock()
    space = G.GraphSpace(clock)
    space.clock = clock
    space.resize(900, 560)
    space.show()
    space.set_members(people(), {})
    fly(space, 8)
    yield space
    space.close()
    space.deleteLater()


def fly(space, seconds):
    end = space.clock.at + seconds
    while space.clock.at < end:
        space.clock.at += 1 / 60
        space.on_frame()


def note(name, session="api", needs=True, at=1.0):
    return SM.Note(name, session, needs, 80, at)


def reading(space, *notes):
    """One reading of the sessions, as TeamsSpace.set tells the space of it."""
    space.set_notes(notes)
    new = space.notes_new()
    space.scenes.know(PH.Known({YOU: space.notes_unread()} if notes else {}), space.clock.at + 1e6)
    space.notes_leave(new)
    return [(g.a, g.b, g.kind, g.special) for g in space.flows.going]


def blocks(space):
    return space.scenes.stacks[YOU].blocks if YOU in space.scenes.stacks else []


def reds(space):
    act = space.scenes.stacks[YOU]
    return sum(q.ink == PH.Notes.RED for q in act.show(space.clock.at, space.scenes.stage).under)


def test_what_was_there_at_the_start_stands_and_does_not_fly(space):
    assert reading(space, note("1"), note("2", "ui")) == []
    assert len(blocks(space)) == 2
    assert not space.scenes.busy()


def test_a_new_one_flies_as_a_question_or_as_plain_words_and_stays(space):
    reading(space)
    going = reading(space, note("1"), note("2", "ui", needs=False))
    assert going == [("shop/api", YOU, "question", "waits"), ("shop/ui", YOU, "plain", "waits")]
    fly(space, 0.5)
    assert all(b.on == float("-inf") or b.on > space.clock.at for b in blocks(space))  # none lies before its message is there
    fly(space, 12)
    assert not space.flows.going and len(blocks(space)) == 2 and not space.scenes.busy()
    assert reds(space) > 0
    assert reading(space, note("1"), note("2", "ui", needs=False)) == []  # the same reading again: nothing flies


def test_only_what_needs_something_has_a_red_edge(space):
    reading(space, note("1", needs=False))
    assert reds(space) == 0
    reading(space, note("1", needs=False), note("2"))
    fly(space, 12)
    assert reds(space) > 0


def test_it_keeps_the_colour_of_its_session_all_the_way(space):
    reading(space)
    reading(space, note("1"))
    fly(space, 0.3)
    flow = space.flows.going[0].flow
    assert flow.colour(0.0) == flow.colour(1.0)


def test_two_of_one_session_at_once_have_a_place_each(space):
    reading(space)
    reading(space, note("1"), note("2"))
    assert [g.how.arrive for g in space.flows.going] == ["beside you 0", "beside you 1"]
    fly(space, 16)
    assert len(blocks(space)) == 2 and not space.scenes.busy()


def test_more_than_are_seen_are_told_by_the_dots(space):
    reading(space, *(note(str(i)) for i in range(5)))
    five = len(space.scenes.stacks[YOU].show(space.clock.at, space.scenes.stage).under)
    assert reading(space, *(note(str(i)) for i in range(6))) == [("shop/api", YOU, "question", "")]
    fly(space, 12)
    assert len(space.scenes.stacks[YOU].show(space.clock.at, space.scenes.stage).under) == five + 3


def test_of_many_at_once_three_come_one_behind_the_other_and_the_rest_stand_there(space):
    reading(space)
    names = ["api", "ui", "docs", "c1"]
    many = [note(f"{i:02}", names[i % 4], needs=i % 2 == 0, at=float(i)) for i in range(12)]
    going = reading(space, *many)
    assert [a for a, *_ in going] == ["shop/docs", "/c1", "shop/api"]  # the third to the fifth: the top of what is seen
    assert [g.how.arrive for g in space.flows.going] == ["beside you 2", "beside you 3", "beside you 4"]
    fly(space, 0.5)
    lie = [b.unread.id[0] for b in blocks(space) if b.into is not None and b.on < space.clock.at]
    assert len(blocks(space)) == 12 and lie == [n.id for n in many[:2] + many[5:]]
    assert sum(g.begun for g in space.flows.going) == 1
    starts = []
    while space.flows.going:
        fly(space, 1 / 30)
        starts = [g.flow.start for g in space.flows.going if g.begun and g.flow is not None and g.flow.start not in starts] + starts
    fly(space, 0.1)
    assert len(set(starts)) == 3 and all(b.on < space.clock.at for b in blocks(space))
    assert reading(space, *many) == [] and len(blocks(space)) == 12


def test_your_answer_takes_it_along(space):
    reading(space, note("1"), note("2", "ui"))
    space.set_notes([note("2", "ui")])  # put away as the answer is out
    assert space.shoot_to_session("api", "Yes, do.")
    rides = [b for b in blocks(space) if b.ride is not None]
    assert [b.unread.sender for b in rides] == ["shop/api"]
    seen = set()
    for _ in range(300):
        fly(space, 1 / 60)
        if rides[0].gone < space.clock.at and rides[0] in blocks(space):
            box = space.scenes.stacks[YOU].show(space.clock.at, space.scenes.stage).box()
            seen.add(box.width() // 40)
    assert len(seen) > 2  # it went away from the others
    fly(space, 6)
    assert [b.unread.sender for b in blocks(space)] == ["shop/ui"] and not space.scenes.busy()


def test_one_put_away_goes_and_one_brought_back_is_there_again(space):
    reading(space, note("1"), note("2", "ui"))
    space.set_notes([note("2", "ui")])
    fly(space, 4)
    assert len(blocks(space)) == 1 and not space.scenes.busy()
    space.set_notes([note("1"), note("2", "ui")])
    fly(space, 4)
    assert len(blocks(space)) == 2 and not space.flows.going and not space.scenes.busy()
    space.set_notes([])
    fly(space, 5)
    assert not blocks(space) and not space.scenes.busy()


def test_a_long_day_leaves_nothing_behind(space):
    reading(space)
    for i in range(12):
        reading(space, note(str(i)), note(f"{i}b", "ui", needs=False))
        fly(space, 1.7)
        if i % 3 == 0:
            space.set_notes([note(f"{i}b", "ui", needs=False)])
            space.shoot_to_session("api", "Yes.")
        fly(space, 0.4)
    space.set_notes([])
    reading(space)
    fly(space, 25)
    assert not blocks(space) and not space.flows.going and not space.scenes.busy()


def test_with_little_motion_they_only_stand(space):
    space.set_motion("calm")
    reading(space)
    reading(space, note("1"), note("2", needs=False))
    assert len(blocks(space)) == 2 and all(b.into is not None for b in blocks(space))
    assert not space.scenes.busy()
    space.set_notes([note("1")])
    assert len(blocks(space)) == 1


def test_with_special_animations_off_a_letter_stands_there(space, monkeypatch):
    monkeypatch.setattr(PH, "specials_on", lambda: False)
    monkeypatch.setattr(flowing, "specials_on", lambda: False)
    reading(space)
    assert reading(space, note("1")) == [("shop/api", YOU, "question", "")]
    space.set_mail(space.notes_count())
    assert space.mail == {YOU: 1} and not blocks(space)
    space.grab()
    space.set_notes([])
    assert not space.mail


def test_one_whose_session_has_no_dot_stands_too(space):
    reading(space)
    assert reading(space, note("1", session="gone")) == []
    fly(space, 3)
    assert len(blocks(space)) == 1


def test_a_click_on_your_ring_or_on_them_opens_the_inbox(space):
    asked = []
    space.inbox_wanted.connect(lambda: asked.append(1))
    you = space.space.nodes[YOU]
    ring = space.to_screen(you.x, you.y).toPoint()
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=ring)
    assert not asked  # nothing waits: nothing to open
    reading(space, note("1"), note("2", needs=False))
    beside = space.scenes.yours().center()
    assert (beside - ring).manhattanLength() > you.radius
    for spot in (ring, beside):
        QTest.mouseMove(space, spot + QPoint(1, 0))
        QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=spot)
    assert len(asked) == 2
    assert space.notes_words() == "2 notes for you, 1 needs something\nClick to read them"


def test_which_notes_wait():
    def left(one, **more):
        return inbox.Note(one, more.pop("at", 5.0), "s", "ui", "shop", "claude", "x", "words", **more)

    notes = [left("a", at=9.0), left("b", read=True), left("c", kind="tells"), left("d", kind="tells", read=True), left("e", away=True)]
    assert [n.id for n in SM.notes_to_you((n, "s") for n in notes)] == ["b", "c", "a"]


def test_in_the_window_a_note_says_what_its_message_would(qapp, monkeypatch, tmp_path):
    """The same reading brings the note and the words it stands in: one of them is seen to fly."""
    from tabmancer.desktop import main
    from tabmancer.desktop.frame import made_up_world

    with made_up_world(True):
        shown = main.MainWindow(start=False, demo=True)
        shown.resize(1400, 860)
        shown.show()
        try:
            read(shown)
            space = shown.teams.space
            assert space.notes and space.notes_met is not None and not space.flows.going
            inbox.leave("Shall the old page stay?", "needs", session_id="shop-ui-id", who="ui", team="shop", cwd="x", key="t",
                        at=(datetime.now(timezone.utc) + timedelta(seconds=1)).timestamp())
            sent, send = [], space.send
            monkeypatch.setattr(space, "send", lambda a, b, said=None: (sent.append((a, b)), send(a, b, said)))
            said = shown.teams.messages.said
            monkeypatch.setattr(shown.teams.messages, "said", lambda *a: [*said(*a), SM.Spoken("shop/ui", YOU), SM.Spoken("shop/api", YOU)])
            read(shown)
            assert sent.count(("shop/ui", YOU)) == 1 and sent.count(("shop/api", YOU)) == 1
        finally:
            shown.settle()
            shown.close()
            shown.deleteLater()


def read(shown):
    shown.poll()
    for _ in range(2000):
        if not shown.waiting:
            break
        QTest.qWait(10)
    QTest.qWait(50)
