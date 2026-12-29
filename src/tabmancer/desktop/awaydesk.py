"""When the summary of your time away opens (awaysum.Watch says what is due), what its card shows, and what comes of a
click in it. The transcripts are read on a thread of its own.

It opens by itself only over a window you are looking at, with nothing else open in it and nothing being typed: until
then it waits. It never brings the window to the front. The answers go the ways the List and the inbox have (ListAnswers,
InboxDesk); a permission only while Settings allows that."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMenu

from .. import asking, awaysum, errorlog, inbox
from .. import viewmodel as VM
from ..asking import Permit
from ..awaysum import Item, Summary
from ..sessions import Exit, Session
from ..store import DashSnapshot
from . import awaycard, bitsays, listdraw, look, panelpeople, peeknews, teamgraph
from .awaycard import AwayCard, Way
from .bitspeech import Spoken
from .inboxdesk import whose
from .listrows import options_of, wanted
from .panelparts import Face
from .touch import Touch

if TYPE_CHECKING:
    from .main import MainWindow

LINK = "away"  # what a click on Bit's line gives (Spoken.link)
AGAIN_MS = 700  # how often one that waits for its moment looks whether it has come
LONGEST = 700  # characters of a command shown whole in a row; past that it opens on its own (Look)
NEEDS_OK = "Needs your OK"
QUIET_S = 1.5  # without a key or a click before it opens: the first touch after your return is no answer to it
LONG_GONE = 50 * 60.0  # seconds without a touch, after which the next one is looked into soon
ANSWERED, ALLOWED, REFUSED, MEANWHILE = "Answered", "Allowed once", "Refused", "Dealt with meanwhile"


def read(ask: Callable[[], object], relay: Signal, where: str) -> None:
    """On a thread: what ask gives, or None where it failed, to the window's thread."""
    found = None
    try:
        found = ask()
    except Exception as caught:  # noqa: BLE001 - asked again at the next reading, or at the next press of the key
        errorlog.log_error(where, caught)
    try:
        relay.emit(found)
    except RuntimeError:
        pass  # the window has gone meanwhile


def needs_ok(session: Session) -> str:
    """'Needs your OK to run npm test', as Bit says it; what for only where that is known in plain words."""
    said = peeknews.wants(session)
    return f"{NEEDS_OK} {said.removeprefix('wants ')}" if said.startswith("wants to ") else NEEDS_OK


class AwayDesk(QObject):
    """Its parent the window."""

    looked = Signal(object)  # from the thread: (how, Summary or None)
    told = Signal(object)  # from the thread: the Summary the key asked for

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.watch = awaysum.Watch(window.hours.reader)
        self.card: AwayCard | None = None
        self.due: tuple[str, Summary] | None = None  # waits for its moment
        self.line: Summary | None = None  # what Bit said its line of
        self.over: dict[str, str] = {}  # by session: what came of its answer, while the card is open
        self.looker: threading.Thread | None = None
        self.teller: threading.Thread | None = None
        self.noter: threading.Thread | None = None
        self.closed = False
        self.touch = Touch(window)
        self.touch.touched.connect(self.somebody)
        self.last_touch = time.monotonic()
        self.looked.connect(self.found)
        self.told.connect(self.open_told)
        self.timer = QTimer(self)
        self.timer.setInterval(AGAIN_MS)
        self.timer.timeout.connect(self.try_now)
        for signal in (window.list_answers.changed, window.inbox.changed):
            signal.connect(self.follow)
        window.inbox.refused.connect(self.refused)
        window.list_answers.taken.connect(lambda session, words: self.dealt(session, f"{ANSWERED}: {words}"))
        window.list_answers.settled.connect(lambda session, allowed: self.dealt(session, ALLOWED if allowed else REFUSED))
        window.inbox.sent.connect(lambda session, _words: self.dealt(session, ANSWERED))

    def window(self) -> MainWindow:
        return self.parent()  # type: ignore[return-value]

    def somebody(self) -> None:
        """You are at the window: once a minute at most."""
        before, self.last_touch = self.last_touch, time.monotonic()
        self.window().hours.reader.touched()
        if self.last_touch - before > LONG_GONE and self.window().snap is not None:
            QTimer.singleShot(500, self.look_now)  # not at the next reading: you are back

    def look_now(self) -> None:
        if self.window().snap is not None:
            self.refresh(self.window().snap)

    # --- when -------------------------------------------------------------------------------------------------------

    def refresh(self, snap: DashSnapshot) -> None:
        """The store was read."""
        self.follow()
        if self.closed or self.window().demo or self.card is not None or not awaysum.on() or (
                any(thread is not None and thread.is_alive() for thread in (self.looker, self.noter))):
            return
        self.looker = threading.Thread(target=read, args=(lambda watch=self.watch: watch.look(snap), self.looked, "desktop.away"),
                                       daemon=True, name="tabmancer-away")
        self.looker.start()

    def found(self, what: tuple[str, Summary | None] | None) -> None:
        how, told = what or ("", None)
        if self.noter is None or not self.noter.is_alive():  # else it is what was told just now
            self.due = (how, told) if how and told is not None and told.items else None
        self.touch.look_closely(self.due is not None)
        self.try_now()

    def try_now(self) -> None:
        """What is due, if this is a moment for it; else again soon."""
        if self.due is None or self.closed or not awaysum.on():
            self.due = None
            self.timer.stop()
            self.touch.look_closely(False)
            return
        how, told = self.due
        if not (self.free() if how == awaysum.OPEN else self.window().isActiveWindow() and not self.window().said_timer.isActive()):
            self.timer.start()
            return
        self.due = None
        self.timer.stop()
        self.touch.look_closely(False)
        self.dealt_with()
        if how == awaysum.OPEN:
            self.open(told)
        else:
            self.say_line(told)

    def dealt_with(self) -> None:
        """Told. On a thread: a look under way holds the lock while it reads."""
        self.noter = threading.Thread(target=self.watch.shown, daemon=True, name="tabmancer-away-shown")
        self.noter.start()

    def free(self) -> bool:
        """Whether the card may come by itself now: you look at the window, and nothing in it is open or being written."""
        window = self.window()
        return (time.monotonic() - self.touch.pressed >= QUIET_S
                and window.isActiveWindow() and not window.isMinimized() and window.bit_is_down()
                and window._tour is None and window._update_card is None and window._day_card is None
                and window.new_here is None and window._pending_update is None
                and QApplication.activeModalWidget() is None and QApplication.activePopupWidget() is None
                and not any(one.isVisible() for one in window.findChildren(QDialog))
                and not any(one.isVisible() for one in window.findChildren(QMenu))
                and not (window.answer_card.isVisible() or window.permit_card.isVisible())
                and not window.typing() and not isinstance(window.focusWidget(), QLineEdit))

    def say_line(self, told: Summary) -> None:
        waits = any(item.what == awaysum.WAITS for item in told.items)
        kind = bitsays.DONE if bitsays.says(bitsays.DONE) or not waits else bitsays.NEEDS
        self.line = told
        self.window().say(awaycard.line_of(told), 15, kind=kind,
                          spoken=Spoken(awaycard.TITLE + ":", awaycard.line_of(told) + ".", (), "Click here to see it.", link=LINK))

    # --- the card ---------------------------------------------------------------------------------------------------

    def key(self) -> None:
        """y: the summary of the last time away, whatever was said of it; y again puts it away."""
        if self.card is not None:
            self.card.close_it()
        elif self.window().snap is not None and (self.teller is None or not self.teller.is_alive()):
            snap = self.window().snap
            self.teller = threading.Thread(target=read, args=(lambda watch=self.watch: watch.latest(snap), self.told, "desktop.away"),
                                           daemon=True, name="tabmancer-away-key")
            self.teller.start()

    def open_told(self, told: Summary | None) -> None:
        if told is None:
            self.window().say("Your time away could not be read.", 6, look.AMBER)
        else:
            self.open(told)
            self.dealt_with()  # not once more by itself

    def open_line(self) -> None:
        """A click on Bit's line."""
        if self.line is not None:
            self.open(self.line)

    def open(self, told: Summary) -> None:
        window = self.window()
        if self.closed or window.snap is None or self.card is not None:
            return
        self.over, self.due = {}, None
        window.answer_card.leave()
        window.permit_card.leave()
        motion = teamgraph.motion()
        faces = {item: self.face(item) for item in told.items}
        strip = awaysum.strip(told)
        tints = {mark.session: self.tint(mark.session, mark.team) for column in strip.columns for mark in column.marks}
        card = self.card = AwayCard(window, told, faces, tints, window.accent, strip=strip, moves=motion == "full",
                                    bit=window.pet.way != "away", by_itself=awaysum.on())
        card.opened.connect(self.go)
        card.answered.connect(self.answer)
        card.written.connect(self.write)
        card.tab_wanted.connect(self.to_tab)
        card.switched.connect(self.switch)
        card.closed.connect(self.card_closed)
        card.moved.connect(window.pet.stage.later.start)
        self.follow()
        card.open_up()
        window.bit_to_card(card.panel)

    def card_closed(self) -> None:
        self.card = None
        window = self.window()
        window.pet.stage.later.start()  # its edge is no floor any more
        if not window.closed:
            window.back_to_board()

    def session(self, item: Item) -> Session | None:
        snap = self.window().snap
        return snap.sessions.get(item.sessions[0]) if snap is not None and item.sessions else None

    def face(self, item: Item) -> Face:
        window, session = self.window(), self.session(item)
        found = next(iter(panelpeople.faces_for(window.teams.space, window.snap, item.sessions[0])), None) if item.sessions else None
        if found is not None:
            return found
        return Face(item.name, session.cli if session is not None else "claude", live=False,
                    tint=self.tint(item.sessions[0] if item.sessions else "", item.team), key=item.sessions[0] if item.sessions else "")

    def tint(self, session_id: str, team: str) -> str:
        window = self.window()
        if team:
            return window.teams.space.tint(team)
        found = next(iter(panelpeople.faces_for(window.teams.space, window.snap, session_id)), None)
        return found.tint if found is not None else look.MUTED

    def follow(self) -> None:
        """The rows of who waits, as they stand now."""
        if self.card is None or self.window().snap is None:
            return
        questions, permits = self.window().list_answers.waiting(), self.window().list_answers.wants()
        changed = False
        for row in self.card.rows:
            if row.item.what == awaysum.WAITS:
                way = self.way(row.item, questions, permits)
                changed |= way != row.way
                row.set_way(way)
        if changed:
            self.card.laid_again()

    def way(self, item: Item, questions: dict, permits: dict) -> Way:
        window, session, one = self.window(), self.session(item), item.sessions[0]
        tab = session is not None
        if one in self.over:
            return Way(over=self.over[one], tab=False)
        if asked := questions.get(one):
            words, options = " ".join(question.text for question in asked.questions), options_of(asked)
            return Way(awaycard.OPTIONS if options else awaycard.TAB, words or item.words, options=options, asked=asked,
                       picked=window.list_answers.option(one), tab=tab)
        if permit := permits.get(one):
            said = wanted(permit)
            words, whole = said.what or said.words, said.whole and len(said.what) <= LONGEST
            return Way(awaycard.PERMIT if whole else awaycard.LOOK, words if whole else item.words, note=said.words if whole and said.what else "", code=whole,
                       options=(listdraw.ALLOW, listdraw.REFUSE), asked=permit, picked=window.list_answers.option(one), tab=tab)
        if session is not None and VM.needs_attention(session):
            return Way(awaycard.TAB, "" if session.asks else needs_ok(session), tab=tab)
        note = self.note(one)
        if note is not None:
            return Way(awaycard.TAB if window.inbox.why_not(whose(note, window.snap)) else awaycard.WRITE, asked=note.id, tab=tab)
        return Way(over=MEANWHILE, tab=False)

    def note(self, session_id: str) -> inbox.Note | None:
        """What it wrote you that it needs, and still does."""
        window = self.window()
        for note in window.inbox.box.notes:
            if note.kind == inbox.NEEDS and not note.away:
                now = whose(note, window.snap).session
                if session_id in (note.session_id, now.session_id if now is not None else ""):
                    return note
        return None

    # --- what is clicked in it --------------------------------------------------------------------------------------

    def answer(self, item: Item, way: Way, option: int) -> None:
        answers = self.window().list_answers
        if way.kind == awaycard.OPTIONS:
            answers.give(way.asked, option)
        elif way.kind == awaycard.PERMIT and isinstance(way.asked, Permit) and asking.permits_on():
            answers.decide(way.asked, option == 0)
        elif way.kind == awaycard.LOOK:
            self.go(item)
            if not self.window().look_permit(item.sessions[0]):
                self.window().say("Answer in its tab.", 5)

    def write(self, _item: Item, way: Way, words: str) -> None:
        self.window().inbox.answer(way.asked, words)

    def dealt(self, session_id: str, said: str) -> None:
        if self.card is not None:
            self.over[session_id] = said
            self.follow()

    def refused(self, note: str) -> None:
        """What was written did not go out (the window says why): it can be sent again."""
        for row in self.card.rows if self.card is not None else ():
            if row.box is not None and row.way is not None and row.way.asked == note:
                row.box.set_going(False)

    def to_tab(self, item: Item) -> None:
        session = self.session(item)
        self.card.close_it()
        if session is not None:
            (self.window().note_to_tab if session.exit is Exit.RUNNING else self.window().note_to_open)(session)

    def go(self, item: Item) -> None:
        """A row clicked: its team, or its session; a closed one in the list."""
        window, session = self.window(), self.session(item)
        self.card.close_it()
        if item.what != awaysum.WAITS and item.team and item.team in window.snap.team_states:
            window.pick_team(item.team)
        elif session is None:
            window.say(f"{item.name} is not in the list any more.", 5)
        elif session.exit is Exit.RUNNING and window.in_canvas_space():
            window.activity_picked(session.session_id, False)
        else:
            window.show_in_list(session.session_id)

    def switch(self, on: bool) -> None:
        """Turn off, in the card or in Settings."""
        saved = awaysum.set_on(on)
        self.window().away_action.setChecked(awaysum.on())
        if self.card is not None:
            self.card.set_by_itself(awaysum.on(), failed=not saved)
        elif not saved:
            self.window().say(awaycard.NOT_SAVED, 8)
        else:
            self.window().say("After a longer time away, what happened meanwhile is told once you are back." if on else
                              "What happened while you were away is told only when you ask: y.", 6)

    # --- the end ----------------------------------------------------------------------------------------------------

    def settle(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        for thread in (self.looker, self.teller, self.noter):
            if thread is not None:
                thread.join(max(0.0, end - time.monotonic()))

    def close(self) -> None:
        self.closed = True
        self.timer.stop()
        self.touch.deaf()
