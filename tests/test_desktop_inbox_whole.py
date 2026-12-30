"""The inbox from end to end, with the demo's made-up sessions in folders of the test's own: a line in a session's
transcript, the note in the window, an answer on the real team bus as the member's own `tabmancer team listen` prints it,
the note put away. Then what comes between: a question, a session that closes, a team handed over, while you write."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import accounts, demo, handover, inbox, sessions, shutdowns, teambus, teams, typein
from tabmancer.desktop import frame, inboxdesk, look, main
from tabmancer.desktop.teamgraph import YOU
from tabmancer.sessions import Exit

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-inbox-tests"])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    """The demo's window, its notes taken off the transcripts as outside the demo; its ways out are real where a test
    lets them be."""
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, [].append):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(inbox, "_done", set())
    for path in inbox.folder().iterdir():
        path.unlink()
    (inbox.folder() / inbox.SINCE).write_text(str(time.time() - 1), encoding="utf-8")
    made = main.MainWindow(start=False, demo=True, workspace="canvas")
    made.canvas.set_motion("off")
    made.resize(1280, 720)
    made.show()
    read(qapp, made)
    made.inbox.demo = False
    monkeypatch.setattr(inboxdesk.sys, "platform", "win32")
    monkeypatch.setattr(made.inbox, "types", lambda: True)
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


def read(qapp, win) -> None:
    win.poll()
    until(qapp, lambda: not win.waiting)


def member(win, name: str):
    return win.snap.team_states["shop"].sessions[name]


def lone(win, words: str):
    return next(s for s in win.snap.sessions.values() if words in (s.title or ""))


def says(session, words: str, *, works_on: bool) -> None:
    """The session writes a reply into its transcript, as Claude Code does."""
    blocks = [{"type": "text", "text": words}]
    if works_on:
        blocks.append({"type": "tool_use", "id": f"t{uuid.uuid4().hex}", "name": "Read", "input": {"file_path": "a.py"}})
    record = {"type": "assistant", "uuid": str(uuid.uuid4()), "sessionId": session.session_id, "cwd": session.cwd, "entrypoint": "cli",
              "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
              "message": {"role": "assistant", "model": "claude-opus-5-6", "content": blocks,
                          "stop_reason": "tool_use" if works_on else "end_turn"}}
    with open(session.path, "a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(record, separators=(",", ":")) + "\n")


def standing(win) -> list[str]:
    return [slip.note.words for slip in win.canvas.inbox_hud.slips if not slip.note.away]


def start_answer(win, words: str):
    """The newest note opened, and words written to it key by key, not sent yet."""
    notes = win.canvas.inbox_hud.notes
    win.canvas.inbox_hud.unfold()
    if not notes.open_id:
        notes.open(win.canvas.inbox_hud.slips[0].note.id)
    line = notes.whole.box.line
    line.setFocus()
    QTest.keyClicks(line, words)
    return line


# --- all the way ------------------------------------------------------------------------------------------------------

def test_from_a_line_in_a_transcript_to_the_members_own_terminal(qapp, win, monkeypatch):
    monkeypatch.setattr(teams.Team, "uses_bus", property(lambda team: True))
    says(member(win, "api"), "The webhook is in.\n\n[inbox needs] I need the Stripe test key. Where is it?\n\nNow the form.", works_on=True)
    assert standing(win) == []
    read(qapp, win)
    assert standing(win) == ["I need the Stripe test key. Where is it?"]
    slip = win.canvas.inbox_hud.slips[0]
    assert (slip.who, slip.why_not, slip.note.team, slip.note.left) == ("api", "", "shop", True)
    line = start_answer(win, 'In the vault, "stripe-test"; ask <ops> & wait')
    QTest.keyClick(line, Qt.Key.Key_Return)
    assert standing(win) == [] and win.inbox.box.notes[0].away
    heard = subprocess.run([sys.executable, "-m", "tabmancer", "team", "listen", "shop", "api", "--timeout", "5"],
                           check=False, capture_output=True, text=True, encoding="utf-8", timeout=60,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=str(Path(inbox.__file__).parents[1])))
    assert 'In the vault, "stripe-test"; ask <ops> & wait' in heard.stdout and f"from {teams.YOU}" in heard.stdout
    read(qapp, win)
    read(qapp, win)
    assert standing(win) == []  # the line is still in the transcript


def test_a_note_all_its_way_in_the_moving_window(qapp, win, monkeypatch):
    """Line, note, its flight to your ring, the panel, the answer, the note going along with it; another put away, back
    again; then the team is handed over, and the one that is left answers to the fresh lead."""
    monkeypatch.setattr(teams.Team, "uses_bus", property(lambda team: True))
    space, flown = win.teams.space, []
    space.set_motion("full")
    real = space.send
    monkeypatch.setattr(space, "send", lambda a, b, said=None: (flown.append((a, b, getattr(said, "note", False))), real(a, b, said))[1])
    says(member(win, "api"), "[inbox needs] Which address do the receipts come from?", works_on=True)
    says(member(win, "lead"), "[inbox needs] May a guest pay?", works_on=True)
    read(qapp, win)
    assert sorted(one for one in flown if one[1] == YOU) == [("shop/api", YOU, True), ("shop/lead", YOU, True)]
    assert len(space.notes) == 2 and len(standing(win)) == 2
    read(qapp, win)
    assert len([one for one in flown if one[1] == YOU]) == 2  # each once
    until(qapp, lambda: not space.flows.going)
    win.canvas.inbox_hud.notes.open(next(slip.note.id for slip in win.canvas.inbox_hud.slips if slip.who == "api"))
    QTest.keyClick(start_answer(win, "shop@example.com"), Qt.Key.Key_Return)
    assert standing(win) == ["May a guest pay?"] and [note.needs for note in space.notes] == [True]
    assert [row["text"] for row in teambus.messages("shop") if row["from"] == teams.YOU and row["to"] == "api"] == ["shop@example.com"]
    assert [(g.a, g.b) for g in space.flows.going] == [(YOU, "shop/api")]
    assert [b.unread.sender for b in space.scenes.stacks[YOU].blocks if b.ride is not None] == ["shop/api"]  # its note goes along
    left = win.inbox.box.notes[[note.words for note in win.inbox.box.notes].index("May a guest pay?")]
    win.inbox.put_away(left.id)
    assert standing(win) == [] and not space.notes
    win.inbox.take_back()
    assert standing(win) == ["May a guest pay?"] and len(space.notes) == 1
    state, old = win.snap.team_states["shop"], member(win, "lead")
    state.team = handover.next_team(state.team, "\n".join(f"{m.name}: its part" for m in state.team.members if not m.lead))
    old.exit = Exit.CLEAN
    state.sessions["lead"] = win.snap.sessions["fresh-lead"] = type(old)("fresh-lead", old.path, cwd=old.cwd, exit=Exit.RUNNING)
    win.inbox.refresh(win.snap)
    slip = next(slip for slip in win.canvas.inbox_hud.slips if not slip.note.away)
    assert (slip.who, slip.why_not, slip.tab, space.notes[0].session) == ("lead", "", "Its tab", "fresh-lead")


def test_of_twelve_at_once_three_fly_and_none_is_flown_later(qapp, win):
    space = win.teams.space
    space.set_motion("full")
    names, before = [m.name for m in win.snap.team_states["shop"].team.members], len(win.inbox.box.notes)
    for k in range(12):
        says(member(win, names[k % len(names)]), f"[inbox needs] Matter {k}: which way, number {k} or {k + 50}?", works_on=True)
    read(qapp, win)
    assert len(win.inbox.box.notes) - before == 12 == len(space.notes)
    assert space.flows.going
    most = 0
    while space.flows.going:
        now = space.now()
        most = max(most, sum(g.flow is not None and g.flow.start <= now for g in space.flows.going))
        qapp.processEvents()
        time.sleep(0.005)
    assert most <= 3, f"{most} move at once"
    read(qapp, win)
    assert not [g for g in space.flows.going if g.b == YOU]


def test_what_came_while_the_window_was_down_is_there_and_does_not_fly(qapp, win):
    space = win.teams.space
    space.set_motion("full")
    win.setVisible(False)  # hide() is the window's own word for a row
    assert not space.isVisible()
    says(member(win, "api"), "[inbox needs] Which address do the receipts come from?", works_on=True)
    read(qapp, win)
    assert not win.isVisible()
    win.show()
    qapp.processEvents()
    read(qapp, win)
    assert not [g for g in space.flows.going if g.b == YOU] and len(space.notes) == 1 == len(standing(win))


def test_what_a_turn_ends_with_goes_by_itself_once_you_wrote_in_its_tab(qapp, win):
    session = lone(win, "Rate limiting")
    says(session, "Both ways are tested. Shall I turn the limit on for everybody?", works_on=False)
    read(qapp, win)
    asked = win.inbox.turn_questions()[session.session_id]  # on its face and in its row, not listed
    assert asked.words == "Shall I turn the limit on for everybody?" and standing(win) == []
    with open(session.path, "a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps({"type": "user", "uuid": str(uuid.uuid4()), "sessionId": session.session_id, "cwd": session.cwd,
                               "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                               "message": {"role": "user", "content": "Yes, for everybody."}}, separators=(",", ":")) + "\n")
    read(qapp, win)
    assert standing(win) == [] and not win.inbox.turn_questions()


# --- what comes between -----------------------------------------------------------------------------------------------------

def test_a_question_that_comes_before_enter_is_not_answered_with_the_words(qapp, win, monkeypatch):
    """The registry Claude Code writes is read anew: the window has not looked again since."""
    session, typed = lone(win, "Rate limiting"), []
    monkeypatch.setattr(typein, "type_into", lambda *given, **more: typed.append(given) or True)
    inbox.leave("60 a minute?", session_id=session.session_id, who="api-server")
    read(qapp, win)
    line = start_answer(win, "Yes, 60.")
    monkeypatch.setattr(inboxdesk.sessions, "_registry_sessions",
                        lambda: [{"sessionId": session.session_id, "waitingFor": "permission prompt"}])
    QTest.keyClick(line, Qt.Key.Key_Return)
    until(qapp, lambda: not win.canvas.inbox_hud.notes.whole.box.going)
    assert typed == [] and standing(win) == ["60 a minute?"] and line.text() == "Yes, 60."


def become(win, session, what: str, note: inbox.Note) -> None:
    now = win.snap.sessions[session.session_id]
    if what == "asks":
        now.live_state, now.waits_for, now.asked = "blocked", "permission prompt", "Bash?"
    elif what == "closes":
        now.exit = Exit.CLEAN
    else:
        inbox.put_away([note.id])
    win.inbox.refresh(win.snap)
    QApplication.processEvents()


@pytest.mark.parametrize("what", ["asks", "closes", "dealt with in another window"])
def test_keys_meant_for_an_answer_never_become_the_windows(qapp, win, monkeypatch, what):
    """You are in the middle of a word when a reading finds the session at a question, or closed, or the note put away:
    the next letters are no shortcuts of the window, and Enter does not open the picked session."""
    session, opened = lone(win, "Rate limiting"), []
    monkeypatch.setattr(win, "open_all", lambda *given, **more: opened.append(given))
    monkeypatch.setattr(win.opener, "go_to", lambda *given, **more: opened.append(given))
    note = inbox.leave("60 a minute?", session_id=session.session_id, who="api-server")
    read(qapp, win)
    start_answer(win, "Yes, but ")
    hidden, picked = set(win.snap.hidden), win.workspace_mode
    become(win, session, what, note)
    assert win.canvas.inbox_hud.slips[0].why_not or what.startswith("dealt")
    for key in (Qt.Key.Key_X, Qt.Key.Key_Return, Qt.Key.Key_1):
        QTest.keyClick(win.windowHandle(), key)  # as the system gives them: to the window, which finds who has them
        qapp.processEvents()
    assert opened == [] and set(win.snap.hidden) == hidden and win.workspace_mode == picked


@pytest.mark.parametrize("what", ["asks", "closes"])
def test_the_line_you_write_in_does_not_go_from_under_your_hands(qapp, win, what):
    """Why it cannot be sent may stand over it; it goes once you have left it."""
    session = lone(win, "Rate limiting")
    note = inbox.leave("60 a minute?", session_id=session.session_id, who="api-server")
    read(qapp, win)
    line = start_answer(win, "Yes, but e")
    become(win, session, what, note)
    assert line.text() == "Yes, but e" and line.isVisibleTo(win)


@pytest.mark.parametrize("what", ["asks", "closes", "dealt with in another window"])
def test_the_keys_do_not_stay_in_a_line_that_is_gone(qapp, win, what):
    """Else the window's own keys are dead until you click somewhere, and what you type goes where you cannot see it."""
    session = lone(win, "Rate limiting")
    note = inbox.leave("60 a minute?", session_id=session.session_id, who="api-server")
    read(qapp, win)
    line = start_answer(win, "Yes, but e")
    become(win, session, what, note)
    has = QApplication.focusWidget()
    assert has is None or has.isVisibleTo(win), f"the keys go to a hidden {type(has).__name__}: {line.text()!r}"


@pytest.mark.parametrize("how", ["sent", "folded", "put away"])
def test_after_an_answer_the_keys_are_the_windows_again(qapp, win, monkeypatch, how):
    monkeypatch.setattr(typein, "type_into", lambda *given, **more: True)
    monkeypatch.setattr(inboxdesk, "asks_now", lambda session: False)
    inbox.leave("60 a minute?", session_id=lone(win, "Rate limiting").session_id, who="api-server")
    read(qapp, win)
    line, whole = start_answer(win, "Yes, 60."), win.canvas.inbox_hud.notes.whole
    if how == "sent":
        QTest.keyClick(line, Qt.Key.Key_Return)
        until(qapp, lambda: standing(win) == [])
    else:
        QTest.mouseClick(whole.head if how == "folded" else whole.away, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    QTest.keyClick(win.windowHandle(), Qt.Key.Key_X)  # as the system gives it: to the window, which finds who has it
    has = QApplication.focusWidget()
    assert has is None or has.isVisibleTo(win), f"the keys go to a hidden {type(has).__name__}, with {line.text()!r} in it now"


def test_enter_does_not_send_a_draft_that_is_folded_away(qapp, win, monkeypatch):
    typed = []
    monkeypatch.setattr(typein, "type_into", lambda *given, **more: typed.append(given) or True)
    monkeypatch.setattr(inboxdesk, "asks_now", lambda session: False)
    inbox.leave("60 a minute?", session_id=lone(win, "Rate limiting").session_id, who="api-server")
    read(qapp, win)
    start_answer(win, "Not yet, I think")
    monkeypatch.setattr(win, "open_all", lambda *given, **more: None)
    monkeypatch.setattr(win.opener, "go_to", lambda *given, **more: None)
    QTest.mouseClick(win.canvas.inbox_hud.notes.whole.head, Qt.MouseButton.LeftButton)
    QTest.keyClick(win.windowHandle(), Qt.Key.Key_Return)
    end = time.monotonic() + 0.5
    while time.monotonic() < end and not typed:
        qapp.processEvents()
        time.sleep(0.005)
    assert typed == [] and standing(win) == ["60 a minute?"]


def test_a_draft_is_there_again_once_the_question_is_answered(qapp, win):
    session = lone(win, "Rate limiting")
    note = inbox.leave("60 a minute?", session_id=session.session_id, who="api-server")
    read(qapp, win)
    line, now = start_answer(win, "Yes, 60."), win.snap.sessions[session.session_id]
    was = now.live_state, now.waits_for, now.asked
    become(win, session, "asks", note)
    now.live_state, now.waits_for, now.asked = was
    win.inbox.refresh(win.snap)
    qapp.processEvents()
    assert line.isVisibleTo(win) and line.text() == "Yes, 60."


def test_a_handed_over_team_answers_for_what_the_one_before_it_asked(win):
    """The fresh member has the role, and the handover is made now, after the note."""
    state = win.snap.team_states["shop"]
    old = member(win, "lead")
    note = inbox.leave("May a guest pay?", session_id=old.session_id, who="lead", team="shop", cwd=state.team.cwd, at=time.time() - 600)
    lineup = "\n".join(f"{m.name}: its part" for m in state.team.members if not m.lead)
    fresh = handover.next_team(state.team, lineup)
    now = type(old)("fresh-lead", old.path, cwd=old.cwd, exit=Exit.RUNNING)
    old.exit = Exit.CLEAN
    state.team, state.sessions["lead"] = fresh, now
    assert inboxdesk.whose(note, win.snap).session is now


@pytest.mark.parametrize("names", [("acme-one",), ("acme-one", "acme-two")])
def test_an_opened_note_says_its_account_only_where_there_are_more_than_one(qapp, win, tmp_path, names):
    usual = sessions.claude_dir()
    accounts.save_claude_profiles([accounts.ClaudeProfile(name, usual if name == "acme-one" else tmp_path / "other") for name in names])
    assert len(accounts.claude_folders()) == len(names)
    session = lone(win, "Rate limiting")
    inbox.leave("60 a minute?", session_id=session.session_id, who="api-server")
    read(qapp, win)
    win.snap.sessions[session.session_id].account = names[-1]
    win.inbox.refresh(win.snap)
    win.canvas.inbox_hud.notes.open(win.canvas.inbox_hud.slips[0].note.id)
    assert (names[-1] in str(win.canvas.inbox_hud.notes.whole.source.shown)) == (len(names) > 1)


def test_two_hundred_notes_open_and_read_again_soon(qapp, win):
    data = [(f"Note {k}: " + "a few words of it " * 12, f"other-{k}") for k in range(inbox.STAY)]
    for k, (words, sid) in enumerate(data):
        path = inbox.folder() / f"many-{k:05d}.json"
        path.write_text(json.dumps({"id": path.stem, "at": time.time() - k, "session_id": sid, "who": f"tool-{k}", "team": "", "cli": "claude",
                                    "cwd": "", "words": words, "kind": "needs"}), encoding="utf-8")
    inbox.notes()  # Windows looks a new file through the first time
    win.inbox.refresh(win.snap)
    win.canvas.inbox_hud.unfold()
    qapp.processEvents()
    took = []
    for _ in range(10):  # the quickest of them: a shared runner's pauses are not the inbox's (106 ms of five on CI, 2026-12-30)
        began = time.perf_counter()
        win.inbox.refresh(win.snap)
        qapp.processEvents()
        took.append(time.perf_counter() - began)
    assert min(took) < 0.1, f"{1000 * min(took):.0f} ms"


@pytest.mark.parametrize("closed_too", (True, False))
def test_the_classic_panels_have_no_inbox_and_show_no_note_beside_your_ring(qapp, win, monkeypatch, closed_too):
    monkeypatch.setattr(frame, "load_canvas_scope", lambda: closed_too)  # shown with the closed ones, or without
    space = win.teams.space
    says(member(win, "ui"), "[inbox needs] May the old page go?", works_on=True)
    read(qapp, win)
    assert len(space.notes) == 1
    win.apply_workspace("classic", save=False)
    assert not space.notes
    says(member(win, "api"), "[inbox needs] Which port?", works_on=True)
    read(qapp, win)
    assert not space.notes and not win.inbox.callers()
    win.apply_workspace("canvas", save=False)
    assert win.canvas.size() == win.size() and not space.isHidden()  # it stood empty here till the window was resized
    read(qapp, win)
    assert space.isVisible() and len(space.notes) == 2 and win.inbox.callers() == [member(win, "lead").session_id]  # one row
    says(member(win, "lead"), "[inbox needs] Shall it go out today?", works_on=True)
    read(qapp, win)
    flown = [going.a for going in space.flows.going if going.note]
    assert "shop/lead" in flown and "shop/api" not in flown  # what came meanwhile stands there, the new one comes flying
