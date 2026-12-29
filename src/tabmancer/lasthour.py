"""The last hour of the open sessions, for Live: what each did from when to when, what it ran, how long it waited for
you, when you wrote to it, who told whom something, and what happened while you were away. No drawing and no Qt here.

Times are epoch seconds. Nothing is made up: what is not known is told as work or left out, and says so (known).
Everything handed out is frozen and compares by what it holds, so a lane that has not changed is equal to the one
before and need not be drawn anew: what goes on has no end (None), not the time it was read."""

from __future__ import annotations

import threading
import time
from bisect import bisect_left
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from . import teams
from . import viewmodel as VM
from .config import Busy, kept_json, locked, write_json
from .sessions import Exit, Session, _shorten

if TYPE_CHECKING:
    from .hourtrace import Trace
    from .store import DashSnapshot

WORKING, NEEDS, ASKS, WAITING, LIMIT = "working", "needs", "asks", "waiting", "limit"
STATES = (WORKING, NEEDS, ASKS, WAITING, LIMIT)  # at work; needs your OK; asks a question; your turn; at a usage limit
OK, FAILED, TURNED_DOWN = "ok", "failed", "turned down"  # how a call ended; turned down: you said no to it
QUARTER, HOUR = 15 * 60.0, 3600.0


@dataclass(frozen=True)
class Stretch:
    """From when to when it stood in one state. A lane's follow one another in time; between two of them it rested."""

    start: float  # may be before Hour.start: it had begun by then
    end: float | None  # None: it goes on
    state: str  # one of STATES
    words: str = ""  # for in the bar: what it did most lately in it, a command's own sentence or 'Edit store.rs'; the question
    # False, at work: a call in it ran long while no tabmancer looked, and may have waited for your OK in truth.
    # False, a wait: since when is not known, start is when it was first seen.
    known: bool = True


@dataclass(frozen=True)
class Act:
    """One thing it did: a command, an edit, a search."""

    at: float
    end: float | None  # when its result came; None: it still runs, or no result was ever written (ended is "" for both)
    words: str  # 'Edit store.rs', 'Run the ledger tests'
    ran: str = ""  # the command itself, or the file with its folder; "" when words say it all
    ended: str = ""  # OK, FAILED, TURNED_DOWN, or "": it still runs, or how it ended is not known


@dataclass(frozen=True)
class Lane:
    """One open session's time."""

    session: str
    cli: str = "claude"
    stretches: tuple[Stretch, ...] = ()  # in time's order, none over another
    acts: tuple[Act, ...] = ()  # in time's order
    you: tuple[float, ...] = ()  # when you wrote to it, or answered it
    since: float = 0.0  # from when on it is known, where that is later than Hour.start: when the session began; 0.0: all of it


@dataclass(frozen=True)
class Said:
    """A message from one session to another, whatever team each is in."""

    at: float
    sender: str  # session ids; both have a lane
    receiver: str
    gist: str = ""


@dataclass(frozen=True)
class Missed:
    """One thing that happened while you were away. The most urgent first: what still wants you, then what has ended."""

    session: str
    at: float
    what: str  # NEEDS, ASKS, WAITING (it finished and it is your turn), LIMIT, or DONE (it finished and rests)
    words: str = ""  # the question, or what it finished with in one sentence
    still: bool = True  # it stands so now; False: it was at a limit, and goes on again by itself


DONE = "done"


@dataclass(frozen=True)
class Away:
    """You were not at tabmancer's window and wrote to no session."""

    start: float
    end: float | None  # None: you are away still
    missed: tuple[Missed, ...] = ()


@dataclass(frozen=True)
class Hour:
    """All of it, from start to at."""

    at: float = 0.0  # when it was read: "now"
    start: float = 0.0  # the hour's, the quarter's or the day's beginning
    lanes: Mapping[str, Lane] = field(default_factory=dict)  # by session id; every open session has one, an empty one too
    said: tuple[Said, ...] = ()  # in time's order
    away: Away | None = None  # the last time you were; None: not in this time, or not known
    whole: bool = True  # False: still being read for the first time, more is to come


# --- what no transcript tells: the waits as they are seen, and when you were at the window -----------------

FILE, FORMAT = "hours.json", 1
WAITS = (NEEDS, ASKS, WAITING, LIMIT)
KEPT = 26 * 3600.0  # seconds a note is kept: today, and the hour before it
SAVED_EVERY = 60.0  # a change is on disk after this long at most: at a crash no more than that is lost
STAYS = 15 * 60.0  # seconds after a key, a click or a move of the mouse in its window for which you are taken to be there
TOUCH_EVERY = 20.0  # seconds: a touch sooner after the last tells nothing new
BLIND = 30.0  # seconds between two looks from which on nobody was looking (the computer slept)
AWAY_LEAST = 5 * 60.0  # you were not away for less than this
SLACK = 5.0  # seconds a state seen may lag behind what the transcript says


def state_now(session: Session) -> str:
    """How an open session stands, as one of STATES; "": it rests, or waits for its team or a command of its own."""
    if VM.at_limit(session):
        return LIMIT
    if VM.needs_attention(session):
        return ASKS if session.asks else NEEDS
    return {"waiting": WAITING, "working": WORKING}.get(VM.state_id(session), "")


@dataclass
class Seen:
    """A wait as tabmancer saw it."""

    start: float
    end: float | None  # None: it goes on
    state: str
    known: bool  # start is when it began, not when it was first seen
    met: bool = False  # it was seen to go over into something else: you were there for it


def _spans(rows: object) -> list[list[float]]:
    return [[float(a), float(b)] for a, b in (rows if isinstance(rows, list) else []) if a <= b]


def joined(spans: Iterable[list[float]], gap: float = 0.0) -> list[list[float]]:
    """The spans in order, those that touch as one."""
    out: list[list[float]] = []
    for a, b in sorted(spans):
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


class Notes:
    """The waits seen, when tabmancer looked, and when its window was in front. Kept on this computer (hours.json):
    times and states alone, no words. Read once; written by the window that acts, not more often than SAVED_EVERY."""

    def __init__(self) -> None:
        self.waits: dict[str, list[Seen]] = {}
        self.looked: list[list[float]] = []
        self.front: list[list[float]] = []
        self.touches: list[list[float]] = []  # from the first touch of the window to the last, none STAYS after the one before
        self.since = 0.0  # from when on touches are known; 0.0: they are not
        self.changed = False
        self.saved = 0.0
        self.take(kept_json(FILE, aside=True) or {})

    def take(self, data: dict) -> None:
        """What a file holds, beside what is known already. One written by hand or another version tells nothing."""
        if data.get("format") != FORMAT:
            return
        try:
            waits = {str(sid): [Seen(float(a), float(b), str(state), bool(known), bool(met)) for a, b, state, known, met in rows if state in WAITS and a <= b]
                     for sid, rows in data["waits"].items()}
            looked, front, touches = _spans(data["looked"]), _spans(data["front"]), _spans(data.get("touches"))
            since = float(data.get("since") or 0.0)
        except (KeyError, TypeError, ValueError, AttributeError):
            return
        for sid, rows in waits.items():
            mine = self.waits.setdefault(sid, [])
            mine += [s for s in rows if not any(o.state == s.state and o.start <= s.end and (o.end is None or s.start <= o.end) for o in mine)]
            mine.sort(key=lambda s: s.start)
        self.looked, self.front = joined([*self.looked, *looked]), joined([*self.front, *front])
        self.touches = joined([*self.touches, *touches], STAYS)
        self.since = min(filter(None, (self.since, since)), default=0.0)

    def look(self, now: float, sessions: Iterable[Session]) -> None:
        """How the open sessions stand now."""
        ahead = now - self.looked[-1][1] if self.looked else BLIND + 1
        if 0 <= ahead <= BLIND:
            self.looked[-1][1] = now
        elif ahead > 0:
            before = self.looked[-1][1] if self.looked else 0.0
            self.looked.append([now, now])
            for rows in self.waits.values():
                for seen in rows:
                    seen.end = before if seen.end is None else seen.end
        open_now = set()
        for session in sessions:
            sid, state = session.session_id, state_now(session)
            open_now.add(sid)
            rows = self.waits.get(sid)
            last = rows[-1] if rows else None
            if last is not None and last.end is None:
                if last.state == state:
                    continue
                last.end, last.met, self.changed = now, True, True
            if state in WAITS:
                since = session.since.timestamp() if session.since is not None else None
                began = min(now, since) if since is not None else now
                rows = self.waits.setdefault(sid, [])
                if rows and rows[-1].state == state and rows[-1].end is not None and since is not None and since <= rows[-1].end + 1:
                    rows[-1].end, rows[-1].met = None, False  # the same wait, seen again after a time of not looking
                else:
                    rows.append(Seen(max(began, rows[-1].end or 0.0) if rows else began, None, state, since is not None))
                self.changed = True
        for sid, rows in self.waits.items():
            if sid not in open_now and rows and rows[-1].end is None:
                rows[-1].end, self.changed = now, True

    def at_front(self, now: float, on: bool, was: bool) -> None:
        """The window came to the front, went from it, or is there still."""
        if on and not was:
            self.front.append([now, now])
            self.changed = True
            if self.since:
                self.touch(now)  # you brought it there
        elif was and self.front:
            self.front[-1][1] = max(self.front[-1][1], now)
            self.changed = self.changed or not on

    def touch(self, now: float) -> None:
        """You did something in the window, at the front."""
        self.since = self.since or now
        self.touches = joined([*self.touches, [now, now]], STAYS)
        self.changed = True

    def there(self, now: float, front: bool) -> list[list[float]]:
        """When you were at the window: it was in front, and for no longer than STAYS untouched. Before touches were known:
        all the time it was in front. front: it is now, up to this moment."""
        spans = [list(span) for span in self.front] + ([[now, now]] if front else [])
        if not self.since:
            return spans
        if front and len(spans) > 1:
            spans[-2:] = [[spans[-2][0], now]]
        out = [[a, min(b, self.since)] for a, b in spans if a < self.since]
        out += [[max(a, x), min(b, y + STAYS)] for a, b in spans for x, y in self.touches if x <= b and y + STAYS >= a]
        return joined(out)

    def drop(self, before: float) -> None:
        self.waits = {sid: kept for sid, rows in self.waits.items() if (kept := [s for s in rows if s.end is None or s.end > before])}
        self.looked = [s for s in self.looked if s[1] > before]
        kept = [s for s in self.front if s[1] > before]
        self.front = [*self.front[:len(self.front) - len(kept)][-1:], *kept]  # and the last time before it, however long ago
        self.touches = [s for s in self.touches if self.front and s[1] + STAYS >= self.front[0][0]]

    def save(self, now: float) -> None:
        """On disk, beside what another window put there meanwhile. A file that cannot be read now is left alone."""
        self.saved = now
        self.drop(now - KEPT)
        try:
            with locked(FILE, 1):
                there = kept_json(FILE, 1, aside=True)
                if there is None:
                    return
                self.take(there)
                self.drop(now - KEPT)
                write_json(FILE, {"format": FORMAT, "looked": _whole(self.looked), "front": _whole(self.front),
                                  "touches": _whole(self.touches), "since": self.since,
                                  "waits": {sid: [[round(s.start), round(now if s.end is None else max(s.start, s.end)) , s.state, s.known, s.met]
                                                  for s in rows] for sid, rows in self.waits.items()}}, indent=None)
        except (Busy, OSError):
            return  # at the next one
        self.changed = False

    def watched(self, start: float, end: float) -> bool:
        """Whether tabmancer looked all that time."""
        return any(a - SLACK <= start and end <= b + SLACK for a, b in self.looked)


def _whole(spans: list[list[float]]) -> list[list[int]]:
    return [[round(a), round(b)] for a, b in spans]


# --- the reading --------------------------------------------------------------------------------------------

class Reader:
    """Reads the last hour, again and again. look() at every reading of the store, whichever view is shown, so that the
    waits are noted; read() while Live is shown. Both on a thread that is not the GUI's, the same for both or not;
    front() and touched() from any thread, at once."""

    def __init__(self, clock: Callable[[], float] = time.time, acts: bool = True) -> None:
        self.clock = clock
        self.acts = acts  # this window holds the actor lock: it writes the notes
        self._lock = threading.Lock()
        self._notes: Notes | None = None
        self._fronts: deque[tuple[float, bool | None]] = deque()  # when, and what: to the front, from it, or (None) touched
        self._touched = 0.0
        self._front = False
        self._traces: dict[str, Trace] = {}

    def front(self, on: bool) -> None:
        """The window has come to the front (True) or left it."""
        self._fronts.append((self.clock(), on))
        self._touched = 0.0

    def touched(self) -> None:
        """A key, a click or a move of the mouse in the window: only that there was one, for how long you are there."""
        now = self.clock()
        if not 0 <= now - self._touched < TOUCH_EVERY:
            self._touched = now
            self._fronts.append((now, None))

    def look(self, snap: DashSnapshot) -> None:
        with self._lock:
            self._look(snap, self.clock())

    def fronts(self) -> tuple[list[list[float]], bool]:
        """(when you were at the window, oldest first; whether you are now). In front and left alone it is without you."""
        with self._lock:
            notes = self._notes = self._notes or Notes()
            self._take_fronts(notes)
            now = self.clock()
            there = notes.there(now, self._front)
            return there, self._front and bool(there) and there[-1][1] >= now

    def close(self) -> None:
        """The window goes: what was noted is kept."""
        with self._lock:
            if self._notes is not None:
                now = self.clock()
                self._take_fronts(self._notes)
                self._notes.at_front(now, False, self._front)
                self._front = False
                if self.acts:
                    self._notes.save(now)

    def _take_fronts(self, notes: Notes) -> None:
        while self._fronts:
            at, on = self._fronts.popleft()
            if on is not None:
                notes.at_front(at, on, self._front)
                self._front = on
            elif self._front:
                notes.touch(at)

    def _look(self, snap: DashSnapshot, now: float) -> Notes:
        notes = self._notes = self._notes or Notes()
        blind = not notes.looked or now - notes.looked[-1][1] > BLIND
        self._take_fronts(notes)
        if self._front:
            if blind and notes.front:  # in front while the computer slept: nobody was there
                notes.front.append([now, now])
            else:
                notes.at_front(now, True, True)
        notes.look(now, open_sessions(snap))
        if self.acts and (now - notes.saved >= SAVED_EVERY or now < notes.saved):
            notes.save(now)
        return notes

    def read(self, snap: DashSnapshot, start: float = 0.0, budget: float = 0.0) -> Hour:
        """The time from start (0: an hour ago) to now. budget: after so many seconds the transcripts not read yet are
        left for the next call (whole is False then); 0: all of them now."""
        with self._lock:
            now = self.clock()
            start = start or now - HOUR
            notes = self._look(snap, now)
            sessions = {s.session_id: s for s in open_sessions(snap)}
            self._traces = {sid: t for sid, t in self._traces.items() if sid in sessions}
            began, whole, lanes, fresh = time.perf_counter(), True, {}, 0
            lone = lone_ids(snap)
            for sid, session in sessions.items():
                trace = self._traces.get(sid)
                if trace is None or trace.begin > start:
                    if budget and fresh and time.perf_counter() - began > budget:  # one at least each time, or it never ends
                        whole = False
                        lanes[sid] = Lane(sid, session.cli, since=now)
                        continue
                    fresh += 1
                trace = self._trace(session, start, now)
                lanes[sid] = lane_of(session, trace, notes, start, now, sid in lone)
            said = messages(snap, set(sessions), start)
            return Hour(now, start, lanes, said, away(notes, self._traces.values(), sessions, lanes, start, now, self._front), whole)

    def _trace(self, session: Session, start: float, now: float) -> Trace | None:
        from . import hourtrace

        path = transcript(session)
        if path is None:
            return None
        trace = self._traces.get(session.session_id)
        if trace is None or trace.path != Path(path) or trace.begin > start:
            trace = self._traces[session.session_id] = hourtrace.Trace(Path(path), session.cli, start)
        try:
            trace.read()
        except OSError:
            pass  # held or gone for now: as it was read last
        if now - trace.begin > KEPT + HOUR:  # the day is kept, so that Today is there at once after an hour of it
            trace.forget(now - KEPT)
        return trace


def transcript(session: Session) -> Path | None:
    from . import agy

    path = session.path
    return agy.transcript_path(session.session_id) if session.cli == "agy" and (path is None or path.suffix != ".jsonl") else path


def open_sessions(snap: DashSnapshot) -> list[Session]:
    """The open sessions as the window shows them, a team's by whom it waits for. A list first: the store's own thread
    may take a new one in meanwhile."""
    return [s for s in list(snap.sessions.values()) if s.exit is Exit.RUNNING]


def lone_ids(snap: DashSnapshot) -> set[str]:
    """Those whose turn over is yours: the ones of no team, and each team's lead."""
    members = {s.session_id: name for state in snap.team_states.values() for name, s in state.sessions.items() if s is not None}
    leads = {s.session_id for state in snap.team_states.values() if state.team.lead is not None
             and (s := state.sessions.get(state.team.lead.name)) is not None}
    return {sid for sid in list(snap.sessions) if sid not in members or sid in leads}


def lane_of(session: Session, trace: Trace | None, notes: Notes, start: float, now: float, lone: bool) -> Lane:
    """One session's time, out of its transcript, the waits seen, and how it stands now."""
    spans = _spans_of(session, trace, notes, now, lone)
    stretches, doing = [], trace.doing() if trace is not None else None
    for a, b, state, known in spans:
        if b is not None and (b <= start or b - a < 1):
            continue
        words = doing(a, b) if doing is not None and state == WORKING else ""
        if b is None and state == ASKS:
            words = session.asks
        elif b is None and state in (NEEDS, WORKING):
            words = session.last_action or words
        if state == WORKING and known and trace is not None:
            end = now if b is None else b
            known = not any(x < end and y > a and not notes.watched(x, y) for x, y in trace.unsure)
        stretches.append(Stretch(a, b, state, words, known))
    if trace is None:
        return Lane(session.session_id, session.cli, tuple(stretches), since=now)
    born = session.started.timestamp() if session.started is not None else 0.0
    return Lane(session.session_id, session.cli, tuple(stretches), trace.acts(start), tuple(sorted(at for at in trace.you if at > start)),
                born if born > start else 0.0)


Span = tuple[float, "float | None", str, bool]


def _spans_of(session: Session, trace: Trace | None, notes: Notes, now: float, lone: bool) -> list[Span]:
    turns = trace.turns if trace is not None else []
    base: list[Span] = []
    you = sorted(trace.you) if trace is not None else []
    for n, turn in enumerate(turns):
        base.append((turn.start, turn.end, turn.state, True))
        after = turns[n + 1] if n + 1 < len(turns) else None
        if lone and after is not None and turn.over and turn.end is not None and turn.state == WORKING and after.start - turn.end >= 1:
            at = bisect_left(you, after.start - 1)  # it rested till you wrote: it was your turn
            if at < len(you) and you[at] <= after.start + 1:
                base.append((turn.end, after.start, WAITING, True))
    work = [(a, b) for a, b, state, _ in base if state == WORKING]
    for seen in notes.waits.get(session.session_id, ()):
        end = now if seen.end is None else seen.end
        spans = [(seen.start, end)]
        if seen.state in (WAITING, LIMIT):  # seen a moment late, and at work since by its own record
            spans = _without(spans, [(a, now if b is None else b) for a, b in work])
        for a, b in spans:
            if b - a >= 1:
                base = [*_cut(base, a, b, now), (a, b, seen.state, seen.known)]
    state = state_now(session)
    since = session.since.timestamp() if session.since is not None else None
    base.sort(key=lambda s: s[0])
    if state == WORKING:
        if base and base[-1][2] == WORKING and (base[-1][1] is None or now - base[-1][1] < SLACK):
            base[-1] = (*base[-1][:1], None, *base[-1][2:])
        else:  # it works, and its transcript has nothing of it yet
            last = max((now if b is None else b for _, b, _, _ in base), default=0.0)
            began = max(last, since if since is not None else max(last, trace.last if trace is not None else 0.0) or now)
            base = [*_till(base, min(began, now)), (min(began, now), None, WORKING, since is not None)]
    elif state:
        seen = next((s for s in reversed(notes.waits.get(session.session_id, ())) if s.end is None and s.state == state), None)
        began = min(now, since if since is not None else seen.start if seen is not None else now)
        base = [*_till(base, began), (began, None, state, since is not None or (seen is not None and seen.known))]
    else:  # it rests: whatever its transcript left open has ended
        base = [(a, b if b is not None else max(a, min(now, since or (trace.last if trace is not None else now))), s, k) for a, b, s, k in base]
    return sorted(base, key=lambda s: s[0])


def _without(spans: list[tuple[float, float]], taken: list[tuple[float, float]]) -> list[tuple[float, float]]:
    for x, y in taken:
        spans = [part for a, b in spans for part in ((a, min(b, x)), (max(a, y), b)) if part[1] - part[0] > 0]
    return spans


def _till(base: list[Span], end: float) -> list[Span]:
    """The spans as far as end."""
    return [(a, end if b is None else min(b, end), state, known) for a, b, state, known in base if a < end]


def _cut(base: list[Span], start: float, end: float, now: float) -> list[Span]:
    """The spans with start to end taken out."""
    out: list[Span] = []
    for a, b, state, known in base:
        till = now if b is None else b
        if till <= start or a >= end:
            out.append((a, b, state, known))
            continue
        if start - a >= 1:
            out.append((a, start, state, known))
        if till - end >= 1:
            out.append((end, b, state, known))
    return out


def messages(snap: DashSnapshot, opened: set[str], start: float) -> tuple[Said, ...]:
    """What the open sessions told each other since start, one between two teams once."""
    named: dict[str, str | None] = {}
    for state in snap.team_states.values():
        for name, session in state.sessions.items():
            if session is not None:
                named[f"{state.team.name}-{name}"] = session.session_id
    members = set(named.values())
    for sid in opened - members:
        title = snap.sessions[sid].title
        named[sid] = sid
        if title and title != sid:
            named[title] = None if title in named else sid  # two of one name: neither is meant for sure
    found: dict[tuple[str, str, str, int], Said] = {}
    lists = [(state, state.said) for state in snap.team_states.values()] + [(None, snap.lone_said)]
    for state, said in lists:
        own = {name: s.session_id for name, s in state.sessions.items() if s is not None} if state is not None else {}
        absent = {m.name for m in state.team.members} - set(own) if state is not None else set()
        for message in reversed(said):
            at = message.at.timestamp()
            if at <= start:
                break
            if message.sender in (teams.YOU, teams.TABMANCER) or message.receiver == teams.YOU:
                continue
            sender = own.get(message.sender) or (None if message.sender in absent else named.get(message.sender))
            to = list(own.values()) if message.receiver in ("all", "*") else [
                own.get(message.receiver) or (None if message.receiver in absent else named.get(message.receiver))]
            for receiver in to:
                if sender in opened and receiver in opened and sender != receiver:
                    key = (sender, receiver, message.text, round(at / 60))
                    found.setdefault(key, Said(at, sender, receiver, _shorten(message.summary or message.text, 120)))
    return tuple(sorted(found.values(), key=lambda s: (s.at, s.sender, s.receiver)))


def away(notes: Notes, traces: Iterable[Trace], sessions: Mapping[str, Session], lanes: Mapping[str, Lane], start: float,
         now: float, front: bool) -> Away | None:
    """The last time you were at neither the window nor any session, and what came of it."""
    here = [[a, b] for a, b in notes.front] + [[at, at] for t in traces for at in (*t.you, *t.here)]
    here += [[s.end, s.end] for rows in notes.waits.values() for s in rows if s.end is not None and s.met and s.state in (NEEDS, ASKS)]
    if front:
        here.append([now, now])
    if not notes.front or not here:
        return None  # when you were at the window is not known yet
    here = joined(here, AWAY_LEAST)
    if now - here[-1][1] > AWAY_LEAST:
        gone, back = here[-1][1], None
    elif len(here) > 1:
        gone, back = here[-2][1], here[-1][0]
    else:
        return None
    if (back or now) <= start or gone < notes.front[0][0]:  # before the first note of the window nobody knows where you were
        return None
    missed = []
    for sid, lane in lanes.items():
        last = lane.stretches[-1] if lane.stretches else None
        if last is None:
            continue
        if last.state == WORKING and last.end is None:
            held = next((s for s in reversed(lane.stretches) if s.state == LIMIT and gone < s.start <= (back or now)), None)
            if held is not None:
                missed.append(Missed(sid, held.start, LIMIT, still=False))
            continue
        what = last.state if last.end is None else DONE if last.state == WORKING else ""
        at = last.start if last.end is None else last.end
        if what and gone < at <= (back or now):
            words = last.words if what in (NEEDS, ASKS) else "" if what == LIMIT else sessions[sid].closing
            missed.append(Missed(sid, at, what, words))
    order = (NEEDS, ASKS, WAITING, LIMIT, DONE)
    return Away(gone, back, tuple(sorted(missed, key=lambda m: (order.index(m.what), m.at))))
