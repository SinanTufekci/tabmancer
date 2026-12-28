"""The inbox in the window: the panel's place in Space, over an open session and over the list (spacecanvas.InboxHud),
and what is done with a note there (inboxdesk.py): whose it is today, its answer, the counts. The demo's names only."""

from __future__ import annotations

import importlib
import os
import time
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import demo, inbox, shutdowns, teambus, teams, typein
from tabmancer import viewmodel as VM
from tabmancer.desktop import frame, inboxdesk, inboxnotes, look, main

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-inbox-tests"])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, [].append):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(inbox, "take", lambda sessions, whose: None)  # only the notes of the test
    for note in inbox.notes():
        (inbox.folder() / f"{note.id}.json").unlink()
    made = main.MainWindow(start=False, demo=True, workspace="canvas")
    made.canvas.set_motion("off")
    made.resize(1280, 720)
    made.show()
    made.poll()
    until(qapp, lambda: not made.waiting)
    yield made
    made.settle()
    made.close()
    made.deleteLater()
    qapp.processEvents()


def until(qapp, done, seconds: float = 20.0) -> None:
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)
    assert done()


def member(win, name: str) -> str:
    return win.snap.team_states["shop"].sessions[name].session_id


def lone(win, words: str) -> str:
    return next(s.session_id for s in win.snap.sessions.values() if words in (s.title or ""))


def of_member(win, name: str, words: str = "I need a test card number.", kind: str = inbox.NEEDS, **more) -> inbox.Note:
    return inbox.leave(words, kind, session_id=member(win, name), who=name, team="shop", **more)


def look_again(win) -> None:
    win.inbox.refresh(win.snap)
    QApplication.processEvents()


def really(win, monkeypatch) -> None:
    """As outside the demo, the ways out taken by the test."""
    win.inbox.demo = False
    monkeypatch.setattr(inboxdesk.sys, "platform", "win32")
    monkeypatch.setattr(inboxdesk, "asks_now", lambda session: False)
    monkeypatch.setattr(win.inbox, "types", lambda: True)


# --- where it stands ---

def test_it_stands_under_up_next_and_says_so_when_nothing_is_left(qapp, win):
    canvas, hud = win.canvas, win.canvas.inbox_hud
    assert hud.isVisible() and hud.notes.none.isVisible()
    assert hud.geometry().top() == canvas.activity_hud.geometry().bottom() + 1 + 8
    assert hud.width() == canvas.activity_hud.width() and hud.height() < 80
    for k in range(12):
        of_member(win, "lead", f"Word {k}.")
    look_again(win)
    assert hud.geometry().bottom() < canvas.zoom_hud.geometry().top()  # as many as there are: it scrolls


def test_over_an_open_session_it_is_a_line_and_opened_there_leaves_it_room(qapp, win):
    canvas, hud = win.canvas, win.canvas.inbox_hud
    note = of_member(win, "lead")
    look_again(win)
    win.pick_member("shop", member(win, "api"))
    assert hud.folded and hud.height() == 34 and hud.gist.shown == ("lead: I need a test card number.", True)
    assert canvas.right_hud.y() > hud.geometry().bottom()
    hud.toggle()
    hud.notes.open(note.id)
    assert not hud.folded and canvas.activity_hud.folded  # low window: Up next gave its rows
    assert canvas.right_hud.y() > hud.geometry().bottom() and canvas.right_hud.height() >= 260
    hud.toggle()
    assert not canvas.activity_hud.folded
    canvas.close_preview()
    assert not hud.folded  # as it was before


def test_over_the_list_it_is_a_button_that_opens_over_the_rows(qapp, win):
    canvas, hud = win.canvas, win.canvas.inbox_hud
    of_member(win, "lead")
    look_again(win)
    canvas.set_mode("list")
    assert hud.folded and hud.width() == 126 and not hud.geometry().intersects(canvas.top_hud.geometry())
    margins = canvas.list_layout.contentsMargins()
    hud.toggle()
    assert hud.width() > 240 and not hud.folded and hud.over_words
    assert canvas.list_layout.contentsMargins() == margins  # the rows stay where they are
    canvas.set_mode("space")
    assert not hud.folded and not hud.over_words
    canvas.set_mode("list")
    assert hud.folded


def test_a_narrow_window_puts_the_button_under_the_bar_and_the_rows_under_it(qapp, win):
    win.resize(1000, 640)
    canvas, hud = win.canvas, win.canvas.inbox_hud
    canvas.set_mode("list")
    assert hud.y() > canvas.top_hud.geometry().bottom()
    assert canvas.list_layout.contentsMargins().top() > hud.geometry().bottom()


def test_readings_without_news_move_nothing(qapp, win):
    of_member(win, "lead", "One. " * 60)
    look_again(win)
    hud = win.canvas.inbox_hud
    hud.notes.open(win.inbox.box.notes[0].id)
    QTest.qWait(30)
    was, heights = hud.geometry(), set()
    for _ in range(6):
        look_again(win)
        win.sync_canvas_hud()
        heights.add(hud.geometry().getRect())
    assert heights == {was.getRect()}


# --- whose it is, and the counts ---

def test_a_note_answers_to_whoever_has_the_role_now(qapp, win):
    note = inbox.leave("The key?", session_id="closed-long-ago", who="api", team="shop")
    who = inboxdesk.whose(note, win.snap)
    assert who.member == "api" and who.session.session_id == member(win, "api")
    old = replace(note, at=1000.0)  # of an older team of that name
    assert inboxdesk.whose(old, win.snap).session is None
    assert inboxdesk.whose(replace(old, session_id=member(win, "api")), win.snap).member == "api"


def test_a_note_of_a_session_that_is_gone_or_closed_says_why_it_cannot_be_answered(qapp, win):
    inbox.leave("Are you there?", session_id="nobody", who="old-tool")
    closed = next(s for s in win.snap.sessions.values() if s.exit is not inboxdesk.Exit.RUNNING)
    inbox.leave("And you?", session_id=closed.session_id, who="x", at=time.time() - 60)
    look_again(win)
    gone, shut = win.canvas.inbox_hud.slips
    assert (gone.who, gone.why_not, gone.tab) == ("old-tool", inboxdesk.GONE, "")
    assert (shut.why_not, shut.tab) == (inboxdesk.CLOSED, "Open it")


def test_a_session_counts_once_and_what_only_tells_does_not_count(qapp, win):
    needs = {s.session_id for s in win.snap.sessions.values() if VM.needs_attention(s)}
    top = win.canvas.top_hud
    assert top.counts[0] == len(needs)
    of_member(win, "tests")  # it needs you in its tab already
    of_member(win, "lead")
    of_member(win, "lead", "And another thing.")
    of_member(win, "ui", "Done.", inbox.TELLS)
    look_again(win)
    assert member(win, "tests") in needs and win.inbox.callers()[0] == member(win, "lead")
    assert top.counts[0] == len(needs) + 1
    told = []
    win.sign.tell = lambda _win, count: told.append(count)
    win.inbox.box.read(*[note.id for note in win.inbox.box.notes])
    assert top.counts[0] == told[-1] == len(needs)


# --- what goes back ---

def answer(win, note: inbox.Note, words: str) -> None:
    notes = win.canvas.inbox_hud.notes
    if notes.open_id != note.id:
        notes.open(note.id)
    notes.whole.box.line.setText(words)
    notes.whole.box.send()


def away(win) -> list[str]:
    return [note.words for note in win.inbox.box.notes if note.away]


def test_an_answer_to_a_member_goes_over_the_bus_and_puts_the_note_away(qapp, win, monkeypatch):
    really(win, monkeypatch)
    monkeypatch.setattr(teams.Team, "uses_bus", property(lambda team: True))
    note, sent = of_member(win, "lead"), []
    monkeypatch.setattr(teambus, "send", lambda *given: sent.append(given))
    look_again(win)
    answer(win, note, "4242 4242")
    assert sent == [("shop", teams.YOU, "lead", "4242 4242")] and away(win) == [note.words]
    assert win.canvas.inbox_hud.notes.drafts == {}


def test_a_lone_session_gets_it_typed_and_a_failure_keeps_the_words(qapp, win, monkeypatch):
    really(win, monkeypatch)
    sid, typed, works = lone(win, "Rate limiting"), [], [False]
    note = inbox.leave("60 a minute?", session_id=sid, who="api-server")

    def type_into(session_id, words, *, cli):
        typed.append((session_id, words))
        return works[0]

    monkeypatch.setattr(typein, "type_into", type_into)
    look_again(win)
    box = win.canvas.inbox_hud.notes.whole.box
    answer(win, note, "Yes, 60.")
    until(qapp, lambda: not box.going)
    assert typed == [(sid, "Yes, 60.")] and away(win) == [] and box.line.text() == "Yes, 60."
    works[0] = True
    box.send()
    until(qapp, lambda: not box.going)
    assert len(typed) == 2 and away(win) == [note.words]


def test_nothing_is_typed_where_a_question_has_come_up_since(qapp, win, monkeypatch):
    really(win, monkeypatch)
    typed = []
    monkeypatch.setattr(inboxdesk, "asks_now", lambda session: True)
    monkeypatch.setattr(typein, "type_into", lambda *given, **more: typed.append(given) or True)
    note = inbox.leave("60 a minute?", session_id=lone(win, "Rate limiting"), who="api-server")
    look_again(win)
    box = win.canvas.inbox_hud.notes.whole.box
    answer(win, note, "Yes.")
    until(qapp, lambda: not box.going)
    assert typed == [] and away(win) == [] and box.line.text() == "Yes."


def test_one_answered_in_another_window_is_not_answered_twice(qapp, win, monkeypatch):
    really(win, monkeypatch)
    monkeypatch.setattr(teams.Team, "uses_bus", property(lambda team: True))
    note, sent = of_member(win, "lead"), []
    monkeypatch.setattr(teambus, "send", lambda *given: sent.append(given))
    look_again(win)
    win.canvas.inbox_hud.notes.open(note.id)
    inbox.put_away([note.id])  # there
    win.inbox.answer(note.id, "Again.")
    assert sent == []


def test_folding_the_panel_gives_the_keys_back_and_keeps_the_words(qapp, win):
    note, hud = of_member(win, "lead"), win.canvas.inbox_hud
    look_again(win)
    hud.notes.open(note.id)
    line = hud.notes.whole.box.line
    line.setText("4242")
    for hide, back in ((hud.toggle, hud.toggle), (lambda: win.canvas.set_mode("list"), lambda: win.canvas.set_mode("space"))):
        line.setFocus()
        hide()
        assert win.focusWidget() is not line and win.focusWidget().isVisibleTo(win)
        back()
        assert line.isVisibleTo(win) and line.text() == "4242"


def test_words_begun_for_a_note_dealt_with_elsewhere_stay_till_you_leave_them(qapp, win):
    note, other, hud = of_member(win, "lead"), of_member(win, "api", "And which port?"), win.canvas.inbox_hud
    look_again(win)
    hud.notes.open(note.id)
    box = hud.notes.whole.box
    box.line.setFocus()
    box.line.setText("4242")
    inbox.put_away([note.id])
    look_again(win)
    look_again(win)
    assert box.line.isVisibleTo(win) and box.off and not box.button.isEnabled() and win.focusWidget() is box.line
    box.send()
    assert not box.going
    hud.notes.open(other.id)
    qapp.processEvents()
    assert hud.notes.rows.keys() == {other.id} and win.focusWidget() is not box.line


def test_space_under_it_does_not_paint_its_rows_again(qapp, win, monkeypatch):
    of_member(win, "lead")
    look_again(win)
    QTest.qWait(60)
    drawn = []
    real = inboxnotes.NoteRow.draw
    monkeypatch.setattr(inboxnotes.NoteRow, "draw", lambda row, *given: (drawn.append(row), real(row, *given))[1])
    win.teams.space.update()
    QTest.qWait(60)
    assert drawn == []


def test_put_away_can_be_undone_and_found_again(qapp, win):
    note, hud = of_member(win, "lead"), win.canvas.inbox_hud
    look_again(win)
    win.inbox.put_away(note.id)
    assert hud.bin_btn.text() == "undo" and hud.notes.none.isVisible()
    hud.bin_btn.click()
    assert away(win) == [] and hud.notes.rows.keys() == {note.id}
    win.inbox.put_away(note.id)
    win.inbox.no_undo()
    assert hud.bin_btn.text() == "1 put away"
    hud.bin_btn.click()
    assert hud.bin and hud.notes.rows.keys() == {note.id}
    win.inbox.box.bring_back(note.id)
    assert not hud.bin and hud.notes.rows.keys() == {note.id}


def test_the_bars_count_opens_the_inbox_when_only_it_has_something(qapp, win, monkeypatch):
    monkeypatch.setattr(VM, "needs_attention", lambda session: False)
    note = of_member(win, "lead")
    look_again(win)
    win.canvas.set_mode("list")
    win.jump_needs_you_canvas()
    assert not win.canvas.inbox_hud.folded and win.canvas.inbox_hud.notes.open_id == note.id
