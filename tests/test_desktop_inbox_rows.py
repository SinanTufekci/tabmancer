"""A team's notes as one row of the inbox (inboxteams.TeamRow): what stands in one, Ask me and You decide, what is sent and
marked, and that nothing moves or gets lost meanwhile. The demo's names only."""

from __future__ import annotations

import importlib
import os
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")

from PySide6.QtWidgets import QApplication
from test_desktop_inbox_panel import lone, look_again, member, of_member, qapp, really, until, win  # noqa: F401

from tabmancer import asking, config, inbox, teambus, teams, typein
from tabmancer.desktop import inboxdesk, inboxteams
from tabmancer.sessions import INPUT_NEEDED, Exit


def three(win) -> list[inbox.Note]:  # noqa: F811
    notes = [of_member(win, "lead", "May a guest pay?", at=win.inbox.box_now - 300),
             of_member(win, "api", "More than 60 requests a minute?", at=win.inbox.box_now - 200),
             of_member(win, "tests", "Which day shall it be released?", at=win.inbox.box_now - 100)]
    look_again(win)
    return notes


@pytest.fixture
def shop(win, monkeypatch):  # noqa: F811
    """The demo's window as outside the demo, its team on the bus, what is sent there kept."""
    win.inbox.box_now = time.time()
    really(win, monkeypatch)
    win.sent = []
    monkeypatch.setattr(teambus, "send", lambda team, by, to, words: win.sent.append((team, by, to, words)))
    monkeypatch.setattr(win.inbox, "on_bus", lambda who: bool(who.team))
    return win


def row(win) -> inboxteams.TeamRow:  # noqa: F811
    return win.canvas.inbox_hud.notes.teams["shop"]


def now_of(win, note: inbox.Note) -> inbox.Note:  # noqa: F811
    return next(one for one in inbox.notes() if one.id == note.id)


def lead_is(win, monkeypatch, **facts) -> None:  # noqa: F811
    sid = member(win, "lead")
    session = replace(win.snap.sessions[sid], **facts)
    win.snap.sessions[sid] = session
    win.snap.team_states["shop"].sessions["lead"] = session


# --- what stands in one row ---

def test_a_teams_questions_are_one_row_one_alone_stands_as_it_did_and_the_number_counts_rows(shop):
    hud = shop.canvas.inbox_hud
    alone = of_member(shop, "ui", "Above or below?")
    look_again(shop)
    assert not hud.notes.teams and hud.notes.rows.keys() == {alone.id} and hud.badge.text() == "1"
    three(shop)
    inbox.leave("Keep the old colours?", session_id=lone(shop, "login"), who="web-app")
    inbox.leave("Yesterday had 412 errors.", inbox.TELLS, session_id=member(shop, "api"), who="api", team="shop")
    look_again(shop)
    bundle = row(shop).bundle
    assert (bundle.name, bundle.count, bundle.state) == ("shop", 4, inboxteams.OPEN)
    assert len(hud.notes.rows) == 2  # the lone one's, and what only tells
    assert hud.badge.text() == "2" and hud.notes.needs.title.text() == "NEEDS YOU  2"


def test_a_session_on_its_own_with_two_has_a_row_and_is_asked_itself(shop, monkeypatch):
    sid = lone(shop, "login")
    for words in ("Keep the old colours?", "One cookie or two?"):
        inbox.leave(words, session_id=sid, who="web-app")
    look_again(shop)
    typed = []
    monkeypatch.setattr(typein, "type_into", lambda session_id, words, *, cli: typed.append((session_id, words)) or True)
    monkeypatch.setattr(shop.inbox, "why_not", lambda who: "")
    shop.canvas.inbox_hud.notes.teams[sid].ask.click()
    until(QApplication.instance(), lambda: typed and not shop.inbox.going)
    assert typed[0][0] == sid and "cookie" in typed[0][1] and not any(note.waits for note in inbox.notes())


def test_a_click_unfolds_every_note_of_it_and_each_is_answered_as_before(shop):
    notes, listed = three(shop), shop.canvas.inbox_hud.notes
    row(shop).folded.emit("shop")
    assert listed.rows.keys() == {note.id for note in notes} and all(one.isVisible() and one.inset for one in listed.rows.values())
    listed.open(notes[1].id)
    assert listed.whole.isVisible() and listed.whole.slip.note.id == notes[1].id
    listed.answered.emit(notes[1].id, "Yes.")
    assert shop.sent[-1][2:] == ("api", "Yes.") and row(shop).bundle.count == 2
    row(shop).folded.emit("shop")
    assert not listed.rows and row(shop).isVisible()


def test_asking_for_a_sessions_note_unfolds_its_row_and_your_ring_shows_the_rows(shop):
    notes, listed = three(shop), shop.canvas.inbox_hud.notes
    assert shop.inbox.show("") and not listed.open_id and not listed.rows
    assert shop.inbox.show(member(shop, "api")) and listed.open_id == notes[1].id and listed.whole.isVisible()


def test_a_row_is_one_wherever_it_is_counted_and_leads_to_a_note_of_it(shop):
    of_member(shop, "ui", "Above or below?")
    of_member(shop, "api", "Refunds too?")
    look_again(shop)
    lead = member(shop, "lead")
    assert shop.inbox.callers() == [lead] and list(shop.inbox.calls_with()) == [lead]
    assert shop.inbox.show(lead) and shop.canvas.inbox_hud.notes.whole.slip.note.words == "Refunds too?"


# --- nothing moves under the pointer ---

def test_held_a_lone_note_stays_where_it_stands_when_a_second_of_its_team_comes(shop):
    first, listed = of_member(shop, "ui", "Above or below?"), shop.canvas.inbox_hud.notes
    look_again(shop)
    listed.hold(True)
    of_member(shop, "api", "Refunds too?")
    look_again(shop)
    assert listed.rows.keys() == {first.id} and not listed.teams and listed.waiting == 1
    listed.hold(False)
    assert row(shop).bundle.count == 2 and not listed.waiting


def test_a_row_keeps_its_place_when_another_note_comes_to_it(shop):
    now, listed = shop.inbox.box_now, shop.canvas.inbox_hud.notes
    three(shop)
    inbox.leave("Keep the old colours?", session_id=lone(shop, "login"), who="web-app", at=now - 50)
    look_again(shop)
    before = listed.col.indexOf(row(shop))
    listed.hold(True)
    of_member(shop, "ui", "Above or below?", at=now - 5)
    look_again(shop)
    assert row(shop).bundle.count == 4 and listed.col.indexOf(row(shop)) == before
    listed.hold(False)
    look_again(shop)
    assert listed.col.indexOf(row(shop)) == before


def test_held_and_unfolded_a_new_note_waits_and_is_counted(shop):
    notes, listed = three(shop), shop.canvas.inbox_hud.notes
    listed.unfold("shop")
    listed.hold(True)
    new = of_member(shop, "ui", "Above or below?")
    look_again(shop)
    assert listed.rows.keys() == {note.id for note in notes} and listed.waiting == 1
    assert shop.canvas.inbox_hud.new_btn.isVisible()
    shop.canvas.inbox_hud.show_new()
    assert new.id in listed.rows and not listed.waiting


def test_an_answer_being_written_stays_when_its_note_joins_a_row(shop):
    note, listed = of_member(shop, "ui", "Above or below?"), shop.canvas.inbox_hud.notes
    look_again(shop)
    listed.open(note.id)
    listed.whole.box.line.setText("Abo")
    of_member(shop, "api", "Refunds too?")
    look_again(shop)
    assert listed.open_id == note.id and listed.whole.isVisible() and listed.whole.box.line.text() == "Abo"


# --- Ask me ---

def test_ask_me_sends_one_message_to_the_lead_and_marks_them_only_then(shop):
    notes = three(shop)
    row(shop).ask.click()
    assert [(team, by, to) for team, by, to, _ in shop.sent] == [("shop", teams.YOU, "lead")]
    assert all(note.words in shop.sent[0][3] for note in notes)
    assert all(now_of(shop, note).asked for note in notes)
    assert row(shop).bundle.state == inboxteams.ASKED and not row(shop).ask.isVisible() and not row(shop).decide.isVisible()
    assert shop.canvas.inbox_hud.badge.text() == "0" and not shop.inbox.callers() and not shop.teams.space.notes
    shop.inbox.ask("shop")  # as from another press: nothing waits any more
    assert len(shop.sent) == 1


def test_what_could_not_be_sent_marks_nothing(shop, monkeypatch):
    def fails(*_):
        raise OSError("no room")
    notes, said = three(shop), []
    shop.inbox.said.connect(lambda words, *_: said.append(words))
    monkeypatch.setattr(teambus, "send", fails)
    row(shop).ask.click()
    assert "no room" in said[-1] and not any(now_of(shop, note).asked for note in notes)
    assert row(shop).bundle.state == inboxteams.OPEN and row(shop).ask.isVisible()


def test_a_note_that_comes_after_asking_opens_the_row_again_and_calls(shop):
    three(shop)
    row(shop).ask.click()
    of_member(shop, "ui", "Above or below?")
    look_again(shop)
    assert (row(shop).bundle.state, row(shop).bundle.count, row(shop).bundle.words) == (inboxteams.OPEN, 1, "Above or below?")
    assert shop.canvas.inbox_hud.badge.text() == "1" and shop.inbox.callers() == [member(shop, "lead")]


def test_when_the_others_are_settled_the_row_says_how_many_are_left(shop):
    notes = three(shop)
    row(shop).ask.click()
    inbox.put_away([notes[0].id])
    inbox.not_asked([notes[1].id, notes[2].id])
    look_again(shop)
    assert row(shop).bundle.state == inboxteams.OPEN and row(shop).counted() == "2 left"
    of_member(shop, "ui", "Above or below?")
    look_again(shop)
    assert row(shop).counted() == "3 questions"


def test_all_of_them_back_unsettled_are_questions_as_before(shop):
    notes = three(shop)
    row(shop).ask.click()
    inbox.not_asked([note.id for note in notes])
    look_again(shop)
    assert row(shop).counted() == "3 questions"


# --- You decide ---

def test_you_decide_waits_and_undo_sends_and_marks_nothing(shop):
    notes = three(shop)
    row(shop).decide.click()
    assert row(shop).bundle.state == inboxteams.DECIDING and row(shop).undo.isVisible() and not row(shop).ask.isVisible()
    shop.inbox.tick()
    assert row(shop).bundle.left == inboxdesk.DECIDE_S - 1
    row(shop).undo.click()
    for _ in range(10):
        shop.inbox.tick()
    assert not shop.sent and not any(now_of(shop, note).asked for note in notes) and row(shop).bundle.state == inboxteams.OPEN


def test_you_decide_goes_out_once_for_what_stood_there_then(shop):
    notes = three(shop)
    row(shop).decide.click()
    shop.inbox.decide("shop")
    shop.inbox.ask("shop")
    late = of_member(shop, "ui", "Above or below?")
    for _ in range(10):
        shop.inbox.tick()
    assert len(shop.sent) == 1 and late.words not in shop.sent[0][3]
    assert all(now_of(shop, note).press.endswith(" decide") for note in notes) and now_of(shop, late).waits


def test_another_window_has_done_it_meanwhile(shop):
    notes = three(shop)
    row(shop).decide.click()
    inbox.mark_asked(inbox.ask_me(notes))
    for _ in range(10):
        shop.inbox.tick()
    assert not shop.sent


def test_two_windows_at_once_send_one_and_the_second_is_told(shop, monkeypatch):
    notes, said = three(shop), []
    shop.inbox.said.connect(lambda words, *_: said.append(words))
    look = shop.inbox.box.look_again
    with config.locked(inboxdesk.PRESSING):  # the other one is at it
        row(shop).ask.click()
    assert not shop.sent and said == [inboxdesk.PRESSED] and all(now_of(shop, note).waits for note in notes)

    def just_after():  # it was done between this window's look and its sending
        monkeypatch.setattr(shop.inbox.box, "look_again", look)
        look()
        inbox.mark_asked(inbox.ask_me(notes))
    monkeypatch.setattr(shop.inbox.box, "look_again", just_after)
    row(shop).ask.click()
    look_again(shop)
    assert not shop.sent and said[-1] == inboxdesk.PRESSED and row(shop).bundle.state == inboxteams.ASKED


def test_closed_before_it_went_out_nothing_goes_and_the_notes_stay(shop):
    notes = three(shop)
    row(shop).decide.click()
    shop.inbox.stop()
    shop.inbox.tick()
    assert not shop.sent and all(now_of(shop, note).waits for note in notes)


def test_what_is_for_you_alone_has_no_you_decide(shop):
    for name, words in (("api", "May I push it?"), ("ui", "Shall I delete the old page?")):
        of_member(shop, name, words)
    look_again(shop)
    assert row(shop).ask.isVisible() and not row(shop).decide.isVisible()


# --- the lead cannot be asked, or asks ---

def test_a_closed_lead_is_said_and_can_be_opened(shop, monkeypatch):
    three(shop)
    lead_is(shop, monkeypatch, exit=next(one for one in Exit if one is not Exit.RUNNING))
    look_again(shop)
    opened = []
    shop.inbox.open_wanted.disconnect()
    shop.inbox.open_wanted.connect(opened.append)
    assert row(shop).bundle.why_not == "Its lead is closed." and not row(shop).ask.isVisible() and row(shop).tab.words == "Open it"
    row(shop).tab.click()
    assert [one.session_id for one in opened] == [member(shop, "lead")]
    shop.inbox.ask("shop")
    assert not shop.sent


def test_its_question_makes_the_row_say_so_and_opens_once_only_when_nothing_is_written(shop, monkeypatch):
    three(shop)
    lead_is(shop, monkeypatch, live_state="waiting", waits_for=INPUT_NEEDED, asked="An old question?",
            since=datetime.now(timezone.utc) - timedelta(minutes=3))
    look_again(shop)
    assert row(shop).bundle.state == inboxteams.OPEN  # it asks, but not what you asked for
    row(shop).ask.click()
    assert row(shop).bundle.state == inboxteams.ASKED
    lead_is(shop, monkeypatch, since=datetime.now(timezone.utc) + timedelta(seconds=1))
    look_again(shop)
    assert row(shop).bundle.state == inboxteams.ASKING and row(shop).tab.isVisible() and shop.canvas.inbox_hud.badge.text() == "1"
    sid, opened, free = member(shop, "lead"), [], [False]
    monkeypatch.setattr(asking, "waiting", lambda: {sid: object()})
    monkeypatch.setattr(shop, "canvas_answer_spot", lambda session_id: (None, None))
    monkeypatch.setattr(shop, "canvas_answer", lambda team, session_id: opened.append((team, session_id)))
    monkeypatch.setattr(shop.away, "free", lambda: free[0])
    shop.open_asked()
    assert not opened
    free[0] = True
    shop.open_asked()
    shop.open_asked()
    assert opened == [("shop", sid)]


# --- who is asked after a handover, under an old name, and when typing is all there is ---

def typing(shop, monkeypatch, works=True):
    """No bus: what is typed into a tab is kept; works: whether it got there."""
    typed = []
    monkeypatch.setattr(shop.inbox, "on_bus", lambda who: False)
    monkeypatch.setattr(shop.inbox, "types", lambda: True)
    monkeypatch.setattr(inboxdesk.sys, "platform", "win32")
    monkeypatch.setattr(inboxdesk, "asks_now", lambda session: False)
    monkeypatch.setattr(typein, "type_into", lambda session_id, words, *, cli: typed.append((session_id, words, cli)) or works)
    return typed


def settle(shop):
    until(QApplication.instance(), lambda: not shop.inbox.going)


def test_after_a_handover_the_fresh_lead_is_asked(shop, monkeypatch):
    notes, typed = three(shop), typing(shop, monkeypatch)
    old = member(shop, "lead")
    fresh = replace(shop.snap.sessions[old], session_id="fresh-lead-0001")
    shop.snap.sessions[fresh.session_id] = fresh
    shop.snap.team_states["shop"].sessions["lead"] = fresh
    look_again(shop)
    row(shop).ask.click()
    settle(shop)
    assert [sid for sid, _, _ in typed] == [fresh.session_id] and all(now_of(shop, note).asked for note in notes)


def test_a_new_team_under_an_old_name_is_asked_nothing_of_the_old_ones(shop, monkeypatch):
    notes, typed = three(shop), typing(shop, monkeypatch)
    state = shop.snap.team_states["shop"]
    for name, session in list(state.sessions.items()):
        fresh = replace(session, session_id=f"new-{name}-0001")
        shop.snap.sessions[fresh.session_id] = fresh
        state.sessions[name] = fresh
    made = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()  # well after the old notes, past teams.SKEW
    state.team = replace(state.team, created=made, first=made)
    look_again(shop)
    shop.inbox.ask("shop")
    settle(shop)
    assert not typed and all(now_of(shop, note).waits for note in notes)


@pytest.mark.parametrize("cli", ["claude", "agy"])
def test_a_lead_at_a_permission_is_not_typed_into(shop, monkeypatch, cli):
    notes, typed = three(shop), typing(shop, monkeypatch)
    lead_is(shop, monkeypatch, cli=cli, live_state="waiting", waits_for="permission prompt")
    look_again(shop)
    assert row(shop).bundle.why_not == "Its lead waits for your OK first." and not row(shop).ask.isVisible()
    shop.inbox.ask("shop")
    settle(shop)
    assert not typed and all(now_of(shop, note).waits for note in notes)


def test_a_codex_lead_without_the_bus_is_asked_in_its_tab_by_you(shop, monkeypatch):
    notes, typed = three(shop), typing(shop, monkeypatch)
    lead_is(shop, monkeypatch, cli="codex")
    look_again(shop)
    assert row(shop).bundle.why_not and not row(shop).ask.isVisible() and row(shop).tab.isVisible()
    shop.inbox.ask("shop")
    assert not typed and all(now_of(shop, note).waits for note in notes)


@pytest.mark.parametrize("cli", ["agy", "codex"])
def test_a_lead_of_another_cli_on_the_bus_is_not_told_of_a_dialog(shop, monkeypatch, cli):
    three(shop)
    lead_is(shop, monkeypatch, cli=cli)
    look_again(shop)
    row(shop).ask.click()
    assert len(shop.sent) == 1 and "AskUserQuestion" not in shop.sent[0][3]


def test_what_did_not_reach_the_tab_marks_nothing_and_can_be_pressed_again(shop, monkeypatch):
    notes, typed = three(shop), typing(shop, monkeypatch, works=False)
    row(shop).ask.click()
    settle(shop)
    assert len(typed) == 1 and all(now_of(shop, note).waits for note in notes)
    assert row(shop).bundle.state == inboxteams.OPEN and row(shop).ask.isVisible()
