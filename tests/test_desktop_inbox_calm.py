"""The inbox calmer: what a turn ends with asking stands on its session (its face, its row, Up next), and the inbox lists
what was left on purpose, what needs you apart from what is only to know. Skipped without the desktop extra."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication
from test_desktop_inbox_notes import note, shown  # noqa: F401  (fixture)
from test_desktop_inbox_whole import lone, member, qapp, read, says, standing, until, win  # noqa: F401  (fixtures)

from tabmancer import inbox
from tabmancer.desktop import main

ASKED = "Shall I turn the limit on for everybody?"


def asked(qapp, win):  # noqa: F811
    """A lone session whose turn ended with a question."""
    session = lone(win, "Rate limiting")
    says(session, f"Both ways are tested. {ASKED}", works_on=False)
    read(qapp, win)
    return session.session_id


def test_a_turns_question_stands_on_its_session_and_still_counts(qapp, win):  # noqa: F811
    sid = asked(qapp, win)
    space = win.teams.space
    assert standing(win) == [] and space.turn_asks == {sid: ASKED}
    assert not space.notes  # nothing of it in the stack beside your ring
    assert sid in win.inbox.callers() and sid in win.wanting()


def test_its_bubble_opens_it_beside_the_head_and_seen_it_counts_no_more(qapp, win):  # noqa: F811
    sid = asked(qapp, win)
    win.canvas_answer("", sid)
    card = win.note_card
    assert card is not None and card.isVisible() and card.note.said.toPlainText() == ASKED
    assert sid not in win.inbox.callers()  # seen
    assert sid in win.teams.space.turn_asks  # and still there till you write to it
    win.teams.space.background_clicked.emit()
    assert not card.isVisible() and not win.teams.space.opened


def test_up_next_says_the_question(qapp, win, monkeypatch):  # noqa: F811
    told = []
    monkeypatch.setattr(win.canvas.activity_hud, "set_items", lambda items, more: told.append(items))
    sid = asked(qapp, win)
    assert [ASKED in item.subtitle for item in told[-1] if item.key == sid] == [True]


def test_its_row_has_the_words_and_an_answer_button_that_opens_them(qapp, win):  # noqa: F811
    sid = asked(qapp, win)
    win.canvas.set_mode("list")
    qapp.processEvents()
    win.table.show_rows()
    row = next(row for row in win.table.drawn if row.key == sid)
    assert row.second.words == ASKED and row.second.options == ("Answer",)
    assert row.second.kind == "asks"  # a sentence only said draws no button
    win.look_from_row(sid, QRect(win.mapToGlobal(win.rect().center()), win.rect().size() / 10))
    assert win.note_card.isVisible() and win.note_card.note.said.toPlainText() == ASKED


def test_a_closed_sessions_question_is_listed(qapp, win):  # noqa: F811
    session = lone(win, "Rate limiting")
    closed = next(s for s in win.snap.sessions.values() if s.exit.value != "running" and s.session_id != session.session_id)
    inbox.leave("May the old page go?", session_id=closed.session_id, who="web", left=False, key="closed-one")
    read(qapp, win)
    assert standing(win) == ["May the old page go?"] and closed.session_id not in win.teams.space.turn_asks


def test_the_setting_lists_it_too_and_is_kept(qapp, win):  # noqa: F811
    sid = asked(qapp, win)
    assert not win.listing.isChecked() and win.listing.text() == main.LISTING
    win.listing.trigger()
    assert inbox.questions_listed() and standing(win) == [ASKED] and sid in win.teams.space.turn_asks
    win.listing.trigger()
    assert not inbox.questions_listed() and standing(win) == []


def test_one_left_on_purpose_is_listed_and_stacked(qapp, win):  # noqa: F811
    says(member(win, "api"), "[inbox needs] Which port should it take?", works_on=True)
    read(qapp, win)
    assert standing(win) == ["Which port should it take?"] and len(win.teams.space.notes) == 1
    assert not win.teams.space.turn_asks


def test_what_is_only_to_know_is_not_counted_is_read_by_the_pointer_and_cleared_at_once(shown, qapp):  # noqa: F811
    view = shown(note("api"), note("ui", 9, kind=inbox.TELLS), note("qa", 12, kind=inbox.TELLS))
    assert view.needs.title.text() == "NEEDS YOU  1" and view.tells.isVisible()
    assert view.rows["note-ui"].low and not view.rows["note-api"].low
    assert view.needs.y() < view.rows["note-api"].y() < view.tells.y() < view.rows["note-ui"].y()
    opened, away = [], []
    view.opened.connect(opened.append)
    view.away_wanted.connect(away.append)
    QApplication.sendEvent(view.rows["note-api"], _enter())
    QApplication.sendEvent(view.rows["note-ui"], _enter())
    assert opened == ["note-ui"]
    view._clear()
    assert away == ["note-ui", "note-qa"]


def _enter():
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QEnterEvent
    at = QPointF(4, 4)
    return QEnterEvent(at, at, at)


def test_the_window_waits_for_nothing(qapp, win):  # noqa: F811
    until(qapp, lambda: not win.waiting)


@pytest.mark.parametrize("size", ((1500, 900), (1280, 720)))
def test_the_card_covers_no_other_face_and_its_lines_do_not_stick_together(qapp, win, size):  # noqa: F811
    win.resize(*size)
    qapp.processEvents()
    sid = lone(win, "Rate limiting").session_id
    says(lone(win, "Rate limiting"), "Should paid keys, the ones of the yearly plan too, get more than 60 requests a minute?",
         works_on=False)
    read(qapp, win)
    win.canvas_answer("", sid)
    card, space, canvas = win.note_card, win.teams.space, win.canvas
    qapp.processEvents()
    spot = card.geometry()
    for one in space.head_rects(sid):
        there = QRect(canvas.mapFromGlobal(space.mapToGlobal(one.topLeft())), one.size())
        assert not spot.intersects(there.adjusted(20, 10, -20, -30)), "a face under the card"
    assert canvas.rect().contains(spot)
    assert not any(spot.intersects(QRect(canvas.mapFromGlobal(one.topLeft()), one.size())) for one in canvas.panels(but=card))
    said, source = card.note.said, card.note.source
    assert source.y() >= said.geometry().bottom() and said.height() >= said.fontMetrics().lineSpacing() * 2 - 2
