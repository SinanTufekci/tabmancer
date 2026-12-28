"""Bit and the notes sessions leave you: one that needs something of you and is not read yet calls as a session that waits
in its tab does, here and by the clock, and is counted once."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="the desktop extra is not installed")

import test_desktop_inbox_whole as whole

from tabmancer import inbox
from tabmancer import viewmodel as VM
from tabmancer.desktop import bitpet, peek

qapp, win, read = whole.qapp, whole.win, whole.read  # the demo's window, its notes in a folder of the test's own
WORDS = "Which region should the shop run in?"


def leave(session, words: str = WORDS, kind: str = inbox.NEEDS) -> None:
    assert inbox.leave(words, kind, session_id=session.session_id, who=session.project, cli=session.cli, cwd=session.cwd)


def quiet_one(win):
    """An open session that does not need you by itself."""
    return next(s for s in win.snap.sessions.values() if s.exit is VM.Exit.RUNNING and not VM.needs_attention(s)
                and not VM.at_limit(s) and s.session_id not in win.snap.hidden)


def told(win) -> int:
    return win.pet.life.waiting + win.pet.life.asking


def test_a_note_that_needs_you_calls_bit_once_and_no_more_once_it_is_read(qapp, win, monkeypatch):
    one, before = quiet_one(win), told(win)
    went = []
    monkeypatch.setattr(win, "bit_reacts", lambda how, sid: went.append((how, sid)))
    leave(one)
    read(qapp, win)
    assert told(win) == before + 1 and one.session_id in win.pet.wanting
    assert went.count(("alert", one.session_id)) == 1 and WORDS in win.pet.speech[0]
    read(qapp, win)
    leave(one, "And in which currency?")
    read(qapp, win)
    assert told(win) == before + 1 and went.count(("alert", one.session_id)) == 1  # the same session, called for already
    win.inbox.box.read(*[note.id for note in win.inbox.box.notes])
    assert told(win) == before and one.session_id not in win.pet.wanting  # at once, not at the next reading


def test_one_that_waits_in_its_tab_too_is_counted_once_and_a_note_that_only_tells_not_at_all(qapp, win):
    before = told(win)
    asks = win.snap.sessions[bitpet.wanting(win.snap.sessions.values(), win.snap.hidden)[0]]
    leave(asks)
    leave(quiet_one(win), "The tests pass now.", inbox.TELLS)
    read(qapp, win)
    assert told(win) == before and win.pet.wanting.count(asks.session_id) == 1
    assert asks.session_id not in win.bit_notes  # what it wants in its tab is what is said


def test_bit_says_the_same_number_as_the_taskbar(qapp, win):
    leave(quiet_one(win))
    read(qapp, win)
    needs = {sid for sid, s in win.snap.sessions.items() if VM.needs_attention(s) and sid not in win.snap.hidden}
    assert told(win) == len(needs | set(win.inbox.callers())) == len(needs) + 1


def test_notes_that_wait_when_the_window_opens_or_space_comes_back_are_no_news(qapp, win, monkeypatch):
    leave(quiet_one(win))
    read(qapp, win)
    went = []
    monkeypatch.setattr(win, "bit_reacts", lambda how, sid: went.append(sid))
    win.apply_workspace("classic", save=False)
    read(qapp, win)
    assert not win.bit_notes and not went
    win.apply_workspace("canvas", save=False)
    read(qapp, win)
    assert win.bit_notes and not went


def test_a_click_on_what_bit_says_opens_that_note(qapp, win):
    one = quiet_one(win)
    leave(one)
    read(qapp, win)
    win.bubble_picked(one.session_id)
    assert next(note.words for note in win.inbox.box.notes if note.id == win.canvas.inbox_hud.notes.open_id) == WORDS


def test_by_the_clock_it_is_counted_named_and_a_click_brings_the_window_with_the_note(qapp, win, monkeypatch):
    monkeypatch.setattr(peek, "busy", lambda: False)
    one, tabs = quiet_one(win), []
    monkeypatch.setattr(win.front, "go_to_tab", lambda session: tabs.append(session.session_id))
    leave(one)
    win.showMinimized()
    qapp.processEvents()
    read(qapp, win)
    assert win.peek.waiting == told(win) and win.peek.needs == ()  # no names over other programs unless turned on
    win.names_action.trigger()
    assert [who.words for who in win.peek.needs if who.session == one.session_id] == [f"asks: {WORDS}"]
    asks = next(who.session for who in win.peek.needs if who.session not in win.bit_notes)
    win.peek.opened.emit(asks)
    assert tabs == [asks] and win.isMinimized()  # as before
    win.peek.opened.emit(one.session_id)
    qapp.processEvents()
    assert tabs == [asks] and not win.isMinimized() and win.canvas.inbox_hud.notes.open_id
    win.names_action.trigger()
