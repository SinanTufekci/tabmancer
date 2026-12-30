"""The inbox at work in the window: whose a note is today, what goes back to that session as an answer, and how many
sessions call in notes you have not read. The panel only shows (spacecanvas.InboxHud), inbox.py only keeps.

An answer goes over the team bus to a member of a team on it, else into the session's tab as if you typed it, looked at
anew just before: one at a question or a permission is never typed into, the words would answer that. The note is put
away once the answer is out; what did not go stays in the note's box.

For all the notes of a team (or of a session on its own) at once: Ask me and You decide write to its lead (inbox.ask_me,
inbox.decide), on the same ways. The notes are marked once that is out, never before."""

from __future__ import annotations

import contextlib
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal

from .. import accounts, agy, config, inbox, prompting, sessions, teambus, teams, typein
from .. import viewmodel as VM
from ..actions import clip
from ..sessions import Exit, Session, Status
from . import front, panelpeople
from .inboxnotes import TEAM, Inbox, Slip, calling, grouped, owner
from .inboxteams import Crew
from .panelparts import Face

if TYPE_CHECKING:
    from ..store import DashSnapshot
    from .graphspace import GraphSpace
    from .spacecanvas import InboxHud

CLOSED = "This session is closed. Open it to answer."
GONE = "Its transcript is gone: nobody is there to answer any more."
NOBODY = "Nobody in its team does that part now."
ASKS = "It asks you something in its tab first. Answer that there, then this."
ELSEWHERE = "It cannot be written to from here: answer in its tab."
PRESS_NOT_TYPED = "It did not reach {who}'s tab. The notes are still open."
OTHER_WINDOW = "This note is dealt with already, in another window."
NOT_TYPED = "The words did not reach {who}'s tab. They are still in the note."
DEMO_TAB = "Nothing is typed in the demo. For real, this goes into the tab of {who}."
DEMO_BUS = "Nothing is sent in the demo. For real, this goes to {who} over the team bus."
UNDO_MS = 9000
DECIDE_S = 5  # so long You decide can be taken back
PRESSING = "inbox-press"  # the lock one of the two buttons goes out under
PRESSED = "Another window has dealt with these just now."
SETTLED = "Nothing of that is open any more."
IN_ONE_GO = "{who} asks you what is open in one go."
DECIDES = "{who} decides. What only you can do comes back."
LATER = " It gets to it when this turn ends."


@dataclass(frozen=True)
class Whose:
    """Who a note is of today: a team's member by its name, whatever session it goes on in; else the session."""

    session: Session | None
    team: str = ""
    member: str = ""


_went_on: tuple[DashSnapshot | None, dict[str, list[Session]]] = (None, {})  # inbox.went_on of the last snapshot asked about


def whose(note: inbox.Note, snap: DashSnapshot) -> Whose:
    global _went_on
    if _went_on[0] is not snap:  # asked about each note, some times over, at each reading
        _went_on = snap, inbox.went_on(snap.sessions.values())
    session, state = inbox.now_at(note, snap.sessions, snap.team_states, _went_on[1]), snap.team_states.get(note.team) if note.team else None
    if state is not None:
        for name, playing in state.sessions.items():
            if session is not None and playing is not None and playing.session_id == session.session_id:
                return Whose(session, note.team, name)
        if session is None and teams.its_own(state.team, note.at):
            return Whose(None, note.team, note.who)
    return Whose(session)


def asks_now(session: Session) -> bool:
    """Whether what is typed there would answer a question or a permission, read anew: a moment ago it may not have."""
    if session.cli == "agy":
        return agy._step_info(session.session_id)[0] == agy.STEP_WAITING
    return any(info.get("waitingFor") for info in sessions._registry_sessions() if info.get("sessionId") == session.session_id)


class InboxDesk(QObject):
    changed = Signal()  # who calls is another now
    said = Signal(str, float, str)  # words, seconds, severity: for the window to say
    sent = Signal(str, str)  # session id, words: an answer is out
    refused = Signal(str)  # a note's id: its answer did not go out, said tells why
    tab_wanted = Signal(object)  # the open session whose tab is asked for
    open_wanted = Signal(object)  # the closed one that is to open
    face_wanted = Signal(str)  # the open session whose question is asked for: it stands on it, not in the list
    answer_wanted = Signal(str, str)  # team, session id: its question, to be answered here
    typed = Signal(str, str, object, str, str)  # from the thread that types: note, who, session, words, why not

    def __init__(self, panel: InboxHud, space: GraphSpace, *, demo: bool = False) -> None:
        super().__init__(panel)
        self.panel, self.space, self.demo = panel, space, demo
        self.box = Inbox(self)
        self.snap: DashSnapshot | None = None
        self.seen = True  # the window has a place for it: the classic panels have none, and it calls nobody there
        self.accounts = 0  # how many of Claude Code's there are on this computer
        self.questions_too = inbox.questions_listed()  # else what a turn ended by asking stands on its session
        self.undo: list[str] = []  # put away a moment ago
        self.undo_timer = QTimer(self)
        self.undo_timer.setSingleShot(True)
        self.undo_timer.timeout.connect(self.no_undo)
        self.going: dict[str, inbox.Press] = {}  # by crew: what is on its way to it
        self.deciding: dict[str, tuple[int, frozenset[str]]] = {}  # by crew: seconds left, the notes that stood there then
        self.asked: dict[str, set[str]] = {}  # by crew: the notes its session was asked for
        self.rest: dict[str, frozenset[str]] = {}  # by crew: those of them that came back while others were settled
        self.second = QTimer(self)
        self.second.setInterval(1000)
        self.second.timeout.connect(self.tick)
        notes = panel.notes
        notes.ask_wanted.connect(self.ask)
        notes.decide_wanted.connect(self.decide)
        notes.undo_wanted.connect(self.do_not_decide)
        notes.crew_wanted.connect(self.go_to_crew)
        notes.opened.connect(self.box.read)
        notes.answered.connect(self.answer)
        notes.tab_wanted.connect(self.go)
        notes.away_wanted.connect(self.put_away)
        notes.back_wanted.connect(self.box.bring_back)
        panel.undo_wanted.connect(self.take_back)
        self.box.changed.connect(self.show_notes)
        self.box.failed.connect(lambda words: self.said.emit(words, 8, "warning"))
        self.typed.connect(self.was_typed)

    # --- what it shows ---------------------------------------------------------------------------------------

    def refresh(self, snap: DashSnapshot) -> None:
        """At each reading of the sessions: the notes as they are now, each with whose it is today."""
        self.snap = snap
        if not self.box.look_again():  # else changed has shown them
            self.show_notes()

    def show_notes(self) -> None:
        if self.snap is not None:
            self.accounts = len(accounts.claude_folders())
            slips = [self.slip(note) for note in self.listed()]
            self.came_back(slips)
            self.panel.set_slips(slips, {key: self.crew(key, own) for key, own in self.crews(slips).items()})
            self.changed.emit()

    def turn_questions(self) -> dict[str, inbox.Note]:
        """By session of today: what its turn ended by asking you, till you write to it or put it away."""
        out: dict[str, inbox.Note] = {}
        for note in self.box.notes if self.snap is not None and self.seen else ():
            if not (note.left or note.away) and (session := whose(note, self.snap).session) is not None \
                    and session.exit is Exit.RUNNING and session.session_id not in self.snap.hidden:
                out.setdefault(session.session_id, note)
        return out

    def listed(self) -> list[inbox.Note]:
        """What the inbox lists: all but the questions that stand on their sessions. A closed one's question is listed:
        there is no face to carry it."""
        on_faces = set() if self.questions_too else {note.id for note in self.turn_questions().values()}
        return [note for note in self.box.notes if note.id not in on_faces]

    def list_questions(self, wanted: bool) -> bool:
        saved = inbox.list_questions(wanted)
        self.questions_too = inbox.questions_listed()
        self.show_notes()
        return saved

    def slip(self, note: inbox.Note) -> Slip:
        who = whose(note, self.snap)
        session = who.session
        face = next(iter(panelpeople.faces_for(self.space, self.snap, session.session_id)), None) if session is not None else None
        if face is None:
            face = Face(who.member or note.who, session.cli if session is not None else note.cli, live=False,
                        key=f"{who.team}/{who.member}" if who.member else note.session_id)
        name = who.member or (session.project or clip(session.title, 22) if session is not None else clip(note.who, 22))
        return Slip(note, face, name or "A session", self.why_not(who), session.account if session is not None and self.accounts > 1 else "",
                    "" if session is None else "Its tab" if session.exit is Exit.RUNNING else "Open it",
                    self.crew_of(note, who))

    def why_not(self, who: Whose) -> str:
        """Why it cannot be answered from here; "" when it can."""
        session = who.session
        if session is None:
            return NOBODY if who.member else GONE
        if session.exit is not Exit.RUNNING:
            return CLOSED
        if self.on_bus(who):
            return ""
        if session.status is Status.BACKGROUND:
            return prompting.refusal(session) or ELSEWHERE
        if session.cli not in ("claude", "agy") or not (self.demo or self.types() and sys.platform == "win32"):
            return ELSEWHERE
        return ASKS if VM.needs_attention(session) else ""

    def on_bus(self, who: Whose) -> bool:
        state = self.snap.team_states.get(who.team) if who.team and self.snap is not None else None
        return state is not None and state.team.uses_bus

    def called_by(self) -> list[tuple[str, inbox.Note]]:
        """Each note that calls you (it needs something, is not read), with the session it counts for: its own of today, or
        where it stands in a row with others the one that is asked for them all, so that a row is one everywhere."""
        if self.snap is None or not self.seen:
            return []
        wanted, rows, out = calling(self.box.notes), self.together(), []
        for note in self.box.notes:
            if owner(note) in wanted and note.waits and not note.read:
                session = whose(note, self.snap).session
                if note.id in rows:
                    session = self.answers_for(rows[note.id]).session or session
                out.append((session.session_id if session is not None else owner(note), note))
        return out

    def together(self) -> dict[str, str]:
        """The notes that stand in a row with others, by id: whose row."""
        return {slip.note.id: key for key, own in grouped(self.slip(note) for note in self.listed()).items() for slip in own}

    def callers(self) -> list[str]:
        """The sessions with a note that needs something of you, not read yet: their ids of today, one each, none hidden."""
        return [one for one in dict.fromkeys(one for one, _ in self.called_by()) if one not in self.snap.hidden]

    def calls_with(self) -> dict[str, str]:
        """Those of the callers that do not wait for you in their tab as well, each with its newest such note's words."""
        found: dict[str, str] = {}
        for one, note in self.called_by():
            session = self.snap.sessions.get(one)
            if one not in self.snap.hidden and not (session is not None and VM.needs_attention(session)):
                found.setdefault(one, note.words)
        return found

    # --- a team's notes at once ------------------------------------------------------------------------------

    def crew_of(self, note: inbox.Note, who: Whose) -> str:
        """With whose others a note stands in one row: its team's, where a lead can gather them, else its session's."""
        if note.kind != inbox.NEEDS or note.away:
            return ""
        state = self.snap.team_states.get(who.team) if who.team else None
        if state is not None and state.team.lead is not None:
            return who.team
        return who.session.session_id if who.session is not None else owner(note)

    def crews(self, slips: list[Slip]) -> dict[str, list[Slip]]:
        out: dict[str, list[Slip]] = {}
        for slip in slips:
            if slip.crew:
                out.setdefault(slip.crew, []).append(slip)
        return out

    def answers_for(self, key: str) -> Whose:
        """Who is asked for a crew: its lead of today, or the session itself."""
        state = self.snap.team_states.get(key)
        if state is not None and state.team.lead is not None:
            return Whose(state.sessions.get(state.team.lead.name), key, state.team.lead.name)
        return Whose(self.snap.sessions.get(key))

    def crew(self, key: str, slips: list[Slip]) -> Crew:
        who = self.answers_for(key)
        session, name = who.session, who.team or slips[0].who
        face = next(iter(panelpeople.faces_for(self.space, self.snap, session.session_id)), None) if session is not None else None
        if face is None:
            face = Face(who.member, session.cli if session is not None else "claude", live=False, lead=True,
                        key=f"{who.team}/{who.member}") if who.team else slips[0].face
        why, opens = self.crew_why(who)
        asked = max(slip.note.asked for slip in slips)
        since = VM.waits_since(session) if session is not None else None
        asking = bool(asked and session is not None and session.asks and VM.needs_attention(session)
                      and (since is None or since.timestamp() >= asked))
        return Crew(key, name, face, why, opens, asking, self.deciding.get(key, (0, None))[0], key in self.going,
                    self.rest.get(key, frozenset()))

    def crew_why(self, who: Whose) -> tuple[str, str]:
        """In a few words why nothing can be sent there now, and the button that helps."""
        session = who.session
        if not self.why_not(who):
            return "", ""
        one = "Its lead" if who.team else "It"
        if session is None:
            return f"{one} is gone.", ""
        if session.exit is not Exit.RUNNING:
            return f"{one} is closed.", "Open it"
        if VM.needs_attention(session):
            return (f"{one} asks you something first.", "Answer") if session.asks else (f"{one} waits for your OK first.", "Its tab")
        return "Ask it in its tab.", "Its tab"

    def came_back(self, slips: list[Slip]) -> None:
        """Of what a crew was asked for, what is open again while the others were settled: its row says so."""
        crews, there = self.crews(slips), {note.id for note in self.box.notes if not note.away}
        for key, own in crews.items():
            asked = {slip.note.id for slip in own if slip.note.asked}
            back = {slip.note.id for slip in own if slip.note.waits} & self.asked.get(key, set())
            if asked:
                self.asked[key] = self.asked.get(key, set()) | asked if not back else asked
                self.rest.pop(key, None)
            elif back and self.asked.pop(key) - there:
                self.rest[key] = frozenset(back)
        for kept in (self.asked, self.rest):
            for gone in kept.keys() - crews.keys():
                del kept[gone]

    def open_of(self, key: str) -> list[inbox.Note]:
        """What waits for you in a crew's row, the oldest first."""
        return [note for note in reversed(self.listed()) if note.waits and self.crew_of(note, whose(note, self.snap)) == key]

    def ask(self, key: str) -> None:
        """Ask me: its lead asks you all that is open in one go."""
        if key not in self.going and key not in self.deciding:
            self.press(key)

    def decide(self, key: str) -> None:
        """You decide: it goes out in DECIDE_S, for the notes that stand there now."""
        if self.snap is not None and key not in self.going and key not in self.deciding and (notes := self.open_of(key)):
            self.deciding[key] = DECIDE_S, frozenset(note.mark for note in notes)
            self.second.start()
            self.show_notes()

    def do_not_decide(self, key: str) -> None:
        if self.deciding.pop(key, None) is not None:
            self.show_notes()

    def tick(self) -> None:
        """A second less for each You decide that waits; those that are due go out."""
        due = {key: marks for key, (left, marks) in self.deciding.items() if left <= 1}
        self.deciding = {key: (left - 1, marks) for key, (left, marks) in self.deciding.items() if left > 1}
        if not self.deciding:
            self.second.stop()
        for key, marks in due.items():
            self.press(key, marks)
        self.show_notes()

    def stop(self) -> None:
        """The window closes: what has not gone out does not go, and its notes stay open."""
        self.second.stop()
        self.deciding.clear()

    def press(self, key: str, marks: frozenset[str] | None = None) -> None:
        """marks: You decide, of these notes; None: Ask me, of all that wait."""
        self.box.look_again()  # another window may have done it since the last reading
        if self.snap is None:
            return
        notes, who = [note for note in self.open_of(key) if marks is None or note.mark in marks], self.answers_for(key)
        name = who.member or (who.session.project if who.session is not None else "") or "It"
        if not notes:
            self.said.emit(SETTLED, 5, "")
            self.show_notes()
        elif why := self.why_not(who):
            self.said.emit(why, 8, "warning")
            self.show_notes()
        else:
            press = inbox.ask_me(notes, who.session.cli) if marks is None else inbox.decide(notes)
            self.going[key] = press
            if self.demo:
                self.went(key, name, who.session, self.once(press, lambda: ""),
                          (DEMO_BUS if self.on_bus(who) else DEMO_TAB).format(who=name))
            elif self.on_bus(who):
                self.went(key, name, who.session, self.once(press, partial(self.over_bus, who, press)))
            else:
                threading.Thread(target=self.type_press, args=(TEAM + key, name, replace(who.session), press), daemon=True,
                                 name="tabmancer-inbox-press").start()
                self.show_notes()

    def once(self, press: inbox.Press, send: Callable[[], str]) -> str:
        """send() and the mark of its notes as one step: no two windows send the same. Why it did not go out; "": it did."""
        try:
            with config.locked(PRESSING, tries=1):
                if not press.numbers.keys() <= {note.mark for note in inbox.notes() if note.waits}:
                    return PRESSED
                if not (why := send()):
                    inbox.mark_asked(press)
                return why
        except config.Busy:
            return PRESSED

    def over_bus(self, who: Whose, press: inbox.Press) -> str:
        try:
            teambus.send(who.team, teams.YOU, who.member, press)
        except (OSError, ValueError) as error:
            return f"It could not be sent: {error}"
        return ""

    def type_press(self, one: str, name: str, session: Session, press: inbox.Press) -> None:
        """On a thread of its own, as type_it."""
        why = NOT_TYPED.format(who=name)
        try:
            why = self.once(press, partial(self.into_tab, name, session, press))
        finally:
            with contextlib.suppress(RuntimeError):
                self.typed.emit(one, name, session, press, why)

    def went(self, key: str, name: str, session: Session, why: str, said: str = "") -> None:
        """It is out, and only now its notes are marked; or why not, and they stay as they were."""
        press = self.going.pop(key, None)
        if press is None:
            return
        if why:
            self.said.emit(PRESS_NOT_TYPED.format(who=name) if why == NOT_TYPED.format(who=name) else why, 8, "warning")
        else:
            self.box.asked(press)
            self.sent.emit(session.session_id, str(press))
            self.said.emit(said or (DECIDES if press.decides else IN_ONE_GO).format(who=name) + (LATER if self.busy(session) else ""), 6, "")
        self.show_notes()

    def go_to_crew(self, key: str) -> None:
        """Its question here, else its tab; a closed one is opened."""
        who = self.answers_for(key) if self.snap is not None else Whose(None)
        if (session := who.session) is None:
            return
        if session.exit is not Exit.RUNNING:
            self.open_wanted.emit(session)
        elif session.asks:
            self.answer_wanted.emit(who.team, session.session_id)
        else:
            self.tab_wanted.emit(session)

    def questions_there(self) -> list[tuple[str, str, float]]:
        """The questions you asked for that are there now: team, session id, when you asked."""
        if self.snap is None or not self.seen:
            return []
        out = []
        for key, own in self.crews([self.slip(note) for note in self.listed() if note.asked]).items():
            if self.crew(key, own).asking:
                who = self.answers_for(key)
                out.append((who.team, who.session.session_id, max(slip.note.asked for slip in own)))
        return out

    # --- what you do with one --------------------------------------------------------------------------------

    def note(self, one: str) -> inbox.Note | None:
        return next((note for note in self.box.notes if note.id == one), None)

    def show(self, session_id: str) -> bool:
        """The inbox open, at the newest unread note of this one ("": the newest there is); a question that stands on its
        session is opened there instead."""
        fresh = [note for note in self.box.notes if not (note.read or note.away or note.asked)] if self.snap is not None else []
        found = next((note for note in fresh if not session_id or session_id in (
            note.session_id, getattr(whose(note, self.snap).session, "session_id", ""))), None)
        rows = self.together() if self.snap is not None else {}
        if found is None:  # it calls for the others of its row
            found = next((note for note in fresh if note.id in rows
                          and getattr(self.answers_for(rows[note.id]).session, "session_id", "") == session_id), None)
        if found is not None and found not in self.listed():
            self.face_wanted.emit(whose(found, self.snap).session.session_id)
            return True
        self.panel.unfold()
        if not session_id and found is not None and found.id in rows:
            return True  # its team's row is there, with all it asks
        if found is not None and self.panel.notes.open_id != found.id:
            self.panel.notes.open(found.id)
        return found is not None

    def go(self, one: str) -> None:
        note = self.note(one)
        session = whose(note, self.snap).session if note is not None and self.snap is not None else None
        if session is not None:
            (self.tab_wanted if session.exit is Exit.RUNNING else self.open_wanted).emit(session)

    def put_away(self, one: str) -> None:
        if self.box.put_away(one):
            self.undo.append(one)
            self.panel.offer_undo(True)
            self.undo_timer.start(UNDO_MS)

    def take_back(self) -> None:
        back, self.undo = self.undo, []
        self.no_undo()
        self.box.bring_back(*back)

    def no_undo(self) -> None:
        self.undo_timer.stop()
        self.undo = []
        self.panel.offer_undo(False)

    def answer(self, one: str, words: str) -> None:
        """An answer is wanted: on its way, or why not, and then its words stay."""
        self.box.look_again()  # another window may have answered it since the last reading
        note, snap = self.note(one), self.snap
        if note is None or note.away or snap is None:
            self.refuse(one, OTHER_WINDOW)
            return
        who = whose(note, snap)
        name = who.member or (who.session.project if who.session is not None else note.who)
        if why := self.why_not(who):
            self.refuse(one, why)
        elif self.demo:
            self.out(one, who.session, words, DEMO_BUS.format(who=name) if self.on_bus(who) else DEMO_TAB.format(who=name))
        elif self.on_bus(who):
            try:
                teambus.send(who.team, teams.YOU, who.member, words)
            except (OSError, ValueError) as error:
                self.refuse(one, f"It could not be sent: {error}")
                return
            self.out(one, who.session, words, f"Sent to {name}." + (" It reads it when it gets to it." if self.busy(who.session) else ""))
        else:
            threading.Thread(target=self.type_it, args=(one, name, replace(who.session), words), daemon=True,
                             name="tabmancer-inbox-answer").start()

    def types(self) -> bool:
        """Whether tabmancer types into tabs (WindowFront.types)."""
        return front.TYPES_INTO_TABS

    def busy(self, session: Session) -> bool:
        return VM.state_of(session)[2] > 1

    def type_it(self, one: str, name: str, session: Session, words: str) -> None:
        """On a thread of its own: into its tab, looked at anew first."""
        why = NOT_TYPED.format(who=name)
        try:
            why = self.into_tab(name, session, words)
        finally:  # whatever it came to: the box must not stand at "Sending…" for ever
            with contextlib.suppress(RuntimeError):  # the window has closed meanwhile
                self.typed.emit(one, name, session, words, why)

    def into_tab(self, name: str, session: Session, words: str) -> str:
        """Why it was not typed there; "": it was."""
        if asks_now(session):
            return ASKS
        return "" if typein.type_into(session.session_id, words, cli=session.cli) else NOT_TYPED.format(who=name)

    def was_typed(self, one: str, name: str, session: Session, words: str, why: str) -> None:
        if one.startswith(TEAM):
            self.went(one.removeprefix(TEAM), name, session, why)
            return
        if why:
            self.refuse(one, why)
        else:
            self.out(one, session, words, f"Sent to {name}." + (" It reads it when this turn ends." if self.busy(session) else ""))

    def out(self, one: str, session: Session, words: str, said: str) -> None:
        self.panel.notes.sent(one)
        self.box.put_away(one)
        self.sent.emit(session.session_id, words)
        self.said.emit(said, 5, "")

    def refuse(self, one: str, why: str) -> None:
        self.panel.notes.refused(one)
        self.refused.emit(one)
        self.said.emit(why, 8, "warning")
