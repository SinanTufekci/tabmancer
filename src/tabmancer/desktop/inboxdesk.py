"""The inbox at work in the window: whose a note is today, what goes back to that session as an answer, and how many
sessions call in notes you have not read. The panel only shows (spacecanvas.InboxHud), inbox.py only keeps.

An answer goes over the team bus to a member of a team on it, else into the session's tab as if you typed it, looked at
anew just before: one at a question or a permission is never typed into, the words would answer that. The note is put
away once the answer is out; what did not go stays in the note's box."""

from __future__ import annotations

import contextlib
import sys
import threading
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal

from .. import accounts, agy, inbox, prompting, sessions, teambus, teams, typein
from .. import viewmodel as VM
from ..actions import clip
from ..sessions import Exit, Session, Status
from . import front, panelpeople
from .inboxnotes import Inbox, Slip, calling, owner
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
OTHER_WINDOW = "This note is dealt with already, in another window."
NOT_TYPED = "The words did not reach {who}'s tab. They are still in the note."
DEMO_TAB = "Nothing is typed in the demo. For real, this goes into the tab of {who}."
DEMO_BUS = "Nothing is sent in the demo. For real, this goes to {who} over the team bus."
UNDO_MS = 9000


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
        notes = panel.notes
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
            self.panel.set_slips([self.slip(note) for note in self.listed()])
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
                    "" if session is None else "Its tab" if session.exit is Exit.RUNNING else "Open it")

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

    def callers(self) -> list[str]:
        """The sessions with a note that needs something of you, not read yet: their ids of today, one each, none hidden."""
        if self.snap is None or not self.seen:
            return []
        wanted, out = calling(self.box.notes), []
        for note in self.box.notes:
            if owner(note) in wanted and note.kind == inbox.NEEDS and not (note.read or note.away):
                session = whose(note, self.snap).session
                out.append(session.session_id if session is not None else owner(note))
        return [one for one in dict.fromkeys(out) if one not in self.snap.hidden]

    def calls_with(self) -> dict[str, str]:
        """Those of the callers that do not wait for you in their tab as well, each with its newest such note's words."""
        calls, found = set(self.callers()), {}
        for note in self.box.notes if calls else ():
            session = whose(note, self.snap).session
            one = session.session_id if session is not None else owner(note)
            if one in calls and one not in found and note.kind == inbox.NEEDS and not (note.read or note.away) \
                    and not (session is not None and VM.needs_attention(session)):
                found[one] = note.words
        return found

    # --- what you do with one --------------------------------------------------------------------------------

    def note(self, one: str) -> inbox.Note | None:
        return next((note for note in self.box.notes if note.id == one), None)

    def show(self, session_id: str) -> bool:
        """The inbox open, at the newest unread note of this one ("": the newest there is); a question that stands on its
        session is opened there instead."""
        found = next((note for note in self.box.notes if not (note.read or note.away) and self.snap is not None and (
            not session_id or session_id in (note.session_id, getattr(whose(note, self.snap).session, "session_id", "")))), None)
        if found is not None and found not in self.listed():
            self.face_wanted.emit(whose(found, self.snap).session.session_id)
            return True
        self.panel.unfold()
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
            if asks_now(session):
                why = ASKS
            elif typein.type_into(session.session_id, words, cli=session.cli):
                why = ""
        finally:  # whatever it came to: the box must not stand at "Sending…" for ever
            with contextlib.suppress(RuntimeError):  # the window has closed meanwhile
                self.typed.emit(one, name, session, words, why)

    def was_typed(self, one: str, name: str, session: Session, words: str, why: str) -> None:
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
