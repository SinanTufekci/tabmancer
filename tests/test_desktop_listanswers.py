"""A question answered by a click in its row of the List (desktop/listanswers.py and the table's buttons): what is
clicked is what is given, once, and never by a click that was meant for something else. Skipped without the desktop extra."""

import importlib
import os
import uuid

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

import test_desktop_table
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from test_desktop_main import read, window, world  # noqa: F401
from test_desktop_table import Clock, qapp, running, shown_of, shown_table  # noqa: F401

from tabmancer import asking
from tabmancer.asking import Asking, Option, Permit, Question
from tabmancer.desktop import listdraw, listrows, table
from tabmancer.desktop.listanswers import ListAnswers
from tabmancer.sessions import INPUT_NEEDED

LEFT = Qt.MouseButton.LeftButton


def asks(session: str, *options: str, token: str = "t1") -> Asking:
    options = options or ("Keep them apart (Recommended)", "Drop them")
    question = Question("Old invoices without a customer?", "Old invoices", tuple(Option(o, f"what {o} does") for o in options))
    return Asking(token, session, 0.0, (question,))


@pytest.fixture
def told(monkeypatch):
    """What the sessions wait on, how each stands, and what each was given."""
    way = type("Way", (), {})()
    way.waiting, way.given, way.state, way.why = {}, [], {}, ""

    def answer(asked, answers):
        if not way.why:
            way.given.append((asked.session_id, answers))
            way.waiting.pop(asked.session_id, None)
        return way.why

    monkeypatch.setattr(asking, "waiting", lambda: dict(way.waiting))
    monkeypatch.setattr(asking, "answer", answer)
    monkeypatch.setattr(asking, "state", lambda asked: way.state.get(asked.session_id, "sent"))
    return way


@pytest.fixture
def listed(qapp, shown_table, told):  # noqa: F811
    """The list with one session that asks, its answers wired as the window wires them."""
    snap = test_desktop_table.world()
    snap.sessions["asks"] = running("asks", "waiting", title="Bill them", waits_for=INPUT_NEEDED, asked="Old invoices")
    shown = shown_table(snap)
    clock, answers = Clock(shown), ListAnswers(shown)
    shown.asks, shown.given = answers.waiting, answers.option
    shown.answer.connect(answers.give)
    answers.changed.connect(shown.show_rows)
    told.waiting["asks"] = asks("asks")
    shown.set(snap, shown_of(snap))
    clock.on(1.0)
    clock.on(1.0)
    shown.answers, shown.turn = answers, clock
    yield shown
    answers.looks.stop()


def buttons(shown) -> list[tuple[str, QPoint]]:
    at = shown.keys.index("asks")
    return [(words, box.center().toPoint()) for words, box in listdraw.answers(shown.drawn[at], shown.box(at), shown.places)]


def test_a_click_on_an_answer_gives_it_and_neither_picks_nor_opens_the_row(listed, told):
    opened, picked = [], []
    listed.show_key("busy")
    listed.open_requested.connect(opened.append)
    listed.picked.connect(picked.append)
    (first, spot), (second, _) = buttons(listed)
    assert (first, second) == ("Keep them apart", "Drop them")
    QTest.mouseClick(listed.viewport(), LEFT, pos=spot)  # a double click, as a mouse makes it
    QTest.mouseDClick(listed.viewport(), LEFT, pos=spot)
    QTest.mouseRelease(listed.viewport(), LEFT, pos=spot)
    assert told.given == [("asks", {"Old invoices without a customer?": "Keep them apart (Recommended)"})]
    assert listed.pick == "busy" and not opened and not picked
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[1][1])  # on its way: no second answer
    assert len(told.given) == 1
    see, line = listed.see(), listed.drawn[listed.keys.index("asks")].second
    assert [see.stands(line, n) for n in (0, 1)] == ["down", "off"]


def test_a_press_that_slides_off_gives_nothing_and_beside_the_buttons_is_the_row(listed, told):
    spot = buttons(listed)[0][1]
    QTest.mousePress(listed.viewport(), LEFT, pos=spot)
    assert listed.down == ("asks", 0)
    QTest.mouseRelease(listed.viewport(), LEFT, pos=spot - QPoint(0, 40))
    assert not told.given and listed.down is None
    listed.show_key("busy")
    row = listed.box(listed.keys.index("asks"))
    QTest.mouseClick(listed.viewport(), LEFT, pos=QPoint(listed.places["title"].left + 4, int(row.top()) + 12))
    assert not told.given and listed.pick == "asks"


def test_a_button_takes_no_click_while_rows_move_or_just_after(listed, told, qapp):  # noqa: F811
    """A row may come under a click that was meant for the one before it."""
    snap = listed.snap
    snap.sessions["cut"] = running("cut", "blocked", title="Another one that needs you", project="aaa")
    listed.set(snap, shown_of(snap))
    assert listed.glide is not None
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[0][1])
    listed.turn.on(0.6)
    assert listed.glide is None
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[0][1])
    assert not told.given
    listed.turn.on(table.DEAF)
    told.waiting["asks"] = asks("asks", "Yes", "No", token="t2")  # another question under the pointer
    listed.set(snap, shown_of(snap))
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[0][1])
    assert not told.given
    listed.turn.on(table.DEAF + 0.3)
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[0][1])
    assert [answers for _, answers in told.given] == [{"Old invoices without a customer?": "Yes"}]


def test_the_session_has_it_and_the_tick_goes_to_its_face(listed, told):
    has = []
    listed.answers.taken.connect(lambda session, words: (has.append((session, words)), listed.answered(session)))
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[1][1])
    listed.answers.look()
    assert not has and listed.answers.sent  # still on its way
    told.state["asks"] = "taken"
    listed.answers.look()
    assert has == [("asks", "Drop them")] and not listed.answers.sent and not listed.answers.looks.isActive()
    face = listed.spots["asks"][0]
    begin = listed.squares_of(listed.ticks[0])
    assert not begin
    listed.turn.on(0.05)
    first = listed.squares_of(listed.ticks[0])
    listed.turn.on(1.1)
    there = listed.squares_of(listed.ticks[0])
    assert min(s.x for s in first) > face.at.x() + 100 and max(abs(s.x - face.at.x()) for s in there) < 20
    listed.turn.on(0.6)
    assert listed.mail_of(face, listed.turn.now)[1] == (0.0, -1.0)  # from above
    listed.turn.on(3.0)
    listed.turn.on(0.1)
    assert not listed.ticks and not listed.runs.isActive()


@pytest.mark.parametrize("state", ["failed", "gone", "elsewhere"])
def test_an_answer_that_does_not_arrive_is_said_and_the_question_is_free_again(listed, told, state):
    said = []
    listed.answers.failed.connect(lambda session, why: said.append((session, why)))
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[0][1])
    told.state["asks"] = state
    listed.answers.look()
    assert len(said) == 1 and said[0][0] == "asks" and said[0][1] and not listed.answers.sent and not listed.ticks


def test_an_answer_that_cannot_be_sent_says_why(listed, told):
    said, told.why = [], "Answered elsewhere."
    listed.answers.failed.connect(lambda session, why: said.append((session, why)))
    QTest.mouseClick(listed.viewport(), LEFT, pos=buttons(listed)[0][1])
    assert said == [("asks", "Answered elsewhere.")] and not listed.answers.sent


def test_the_pointer_is_a_hand_over_an_answer_alone(listed):
    port = listed.viewport()

    def to(spot: QPoint) -> Qt.CursorShape:
        listed.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, QPointF(spot), port.mapToGlobal(QPointF(spot)),
                                          Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        return port.cursor().shape()

    spot = buttons(listed)[0][1]
    assert to(spot) == Qt.CursorShape.PointingHandCursor and listed.over == ("asks", 0)
    assert to(spot - QPoint(0, 20)) == Qt.CursorShape.ArrowCursor and listed.over is None


def test_the_window_gives_the_answer_and_says_when_it_did_not_arrive(qapp, window, told, monkeypatch):  # noqa: F811
    shown = window()
    read(qapp, shown)
    session = next(iter(shown.snap.sessions))
    here, said = [], []
    monkeypatch.setattr(shown.teams, "answered_here", lambda *given: here.append(given))
    monkeypatch.setattr(shown, "say", lambda words, *_: said.append(words))
    for state in ("taken", "failed"):
        told.state[session] = state
        shown.table.answer.emit(asks(session), 1)
        shown.list_answers.look()
    assert here == [(session, "Drop them")] and len(told.given) == 2
    assert len(said) == 1 and "answer in its tab" in said[0].lower()


def test_a_question_that_came_while_the_button_was_down_is_not_answered(listed, told):
    spot = buttons(listed)[0][1]
    QTest.mousePress(listed.viewport(), LEFT, pos=spot)
    told.waiting["asks"] = asks("asks", "Drop them all now", "Keep them", token="t2")
    listed.show_rows()
    QTest.mouseRelease(listed.viewport(), LEFT, pos=spot)
    assert told.given == []


def test_only_the_left_button_let_go_gives_an_answer(listed, told):
    spot = buttons(listed)[0][1]
    QTest.mousePress(listed.viewport(), LEFT, pos=spot)
    QTest.mouseRelease(listed.viewport(), Qt.MouseButton.RightButton, pos=spot)
    assert told.given == []
    QTest.mouseRelease(listed.viewport(), LEFT, pos=spot)
    assert len(told.given) == 1


# --- what your OK is wanted for: drawn, and Allow once only where all of it stands there ---------------------


def wanting(shown, tool="Bash", **given) -> tuple[str, list[str]]:
    """What stands in the row of the session that wants your OK, its request being this, and its buttons."""
    permit = Permit(uuid.uuid4().hex, "needs", 0.0, tool, given or {"command": "npm test"}, "C:/demo")
    shown.wants = lambda: {"needs": permit}
    shown.show_rows()
    at = shown.keys.index("needs")
    row, box, end = shown.drawn[at], shown.box(at), shown.places["exit"].left
    assert row.second.wants is permit and row.height == listrows.OPEN_H + listrows.WANTS_H
    made = listdraw.answers(row, box, shown.places)
    first, _ = listdraw.lines(row, box)
    assert all(b.top() >= first + 11 and b.bottom() <= box.bottom() and b.right() <= end for _, b in made)
    runs = listdraw.allowing(row.second, shown.places, listdraw.end_of(row, shown.places))[1]
    return "".join(text for text, _ in runs), [words for words, _ in made]


BOTH = [listdraw.ALLOW, listdraw.REFUSE]


@pytest.fixture
def wants(qapp, shown_table):  # noqa: F811
    snap = test_desktop_table.world()
    snap.sessions["needs"] = running("needs", "waiting", title="Ship them", waits_for="permission prompt")
    shown = shown_table(snap)
    shown.set(snap, shown_of(snap))
    return shown


@pytest.mark.parametrize("wide", [900, 1300])
def test_allow_once_stands_only_beside_the_whole_of_what_is_wanted(wants, qapp, wide):  # noqa: F811
    wants.resize(wide, 600)
    qapp.processEvents()
    assert wanting(wants) == ("npm test", BOTH)
    assert wanting(wants, command="npm test", description="Runs the tests") == ("npm test", BOTH)
    for given in ({"command": "npm test && " * 40}, {"command": "npm test\nnpm run send"}, {"command": "npm test" + " " * 90 + "&& npm run send"},
                  {"command": "npm t\u200best"}, {"command": "npm test", "run_in_background": True}):
        assert wanting(wants, **given)[1] == [listdraw.LOOK], given
    assert wanting(wants, "Edit", file_path="C:\\demo\\src\\cart.py", old_string="a", new_string="b") == ("src\\cart.py", [listdraw.LOOK])
    assert wanting(wants, "Write", file_path="C:/demo-two/cart.py", content="a") == ("C:/demo-two/cart.py", [listdraw.LOOK])  # not in its project


def test_no_letter_of_a_command_beside_allow_once_is_ever_cut(wants):
    allowed = 0
    for long in range(4, 200, 3):
        there, buttons = wanting(wants, command="x" * long)
        assert there == "x" * long or buttons == [listdraw.LOOK]
        allowed += buttons == BOTH
    assert 0 < allowed < 66


def test_what_it_was_last_seen_to_do_never_stands_beside_allow_once(wants):
    wants.sessions[wants.keys.index("needs")].last_action = "Run npm run send"
    assert wanting(wants) == ("npm test", BOTH)
