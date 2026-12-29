"""What happened while you were away, told once you are back at tabmancer's window. No drawing and no Qt here.

You are away from when you last had tabmancer's window in front, or wrote to a session, till you do either again. Under
an hour nothing is said; under four Bit says a line; from then on the summary opens by itself, once. No model is asked,
and nothing said is kept: on disk are only when it was last shown (away.json) and whether you want it (config.json).

For the window: one Watch. look() after each reading of the store, on a thread; shown() when it is; latest() for the key."""

from __future__ import annotations

import itertools
import shutil
import subprocess
import threading
import time
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from pathlib import Path
from typing import TYPE_CHECKING

from . import hourtrace, lasthour
from .config import merge_json, read_json, write_json
from .lasthour import WORKING
from .sessions import Exit, Session, Status, folder_key
from .viewmodel import at_limit, lifts, needs_attention

if TYPE_CHECKING:
    from . import inbox
    from .lasthour import Reader
    from .store import DashSnapshot

WAITS, DONE, STUCK = "waits", "done", "stuck"
LINE, OPEN = "line", "open"  # what is due: a line of Bit's, or the summary by itself; "": nothing


@dataclass(frozen=True)
class Item:
    """A team, a session of no team, or a member that waits for you itself."""

    what: str  # WAITS: it wants an answer or your OK; DONE: it finished; STUCK: it stopped before that, and will not go on
    sessions: tuple[str, ...]  # ids: a team's lead first
    name: str  # the team's, the member's (team then says whose) or the session's title
    project: str
    team: str  # "" for a session of no team
    words: str  # one sentence: the question, what its last reply comes to, or why it is stuck; "" where that is not known
    at: float  # since when it waits or is stuck, or when it finished
    commits: int = 0  # made in that time in its folders
    working: bool = False  # DONE, and the team is still at work: words are its lead's latest


@dataclass(frozen=True)
class Mark:
    """A moment in the strip of hours: a session finished something, or stopped before it was done."""

    at: float
    session: str
    name: str  # as its item's: the team's, or the session's title
    team: str
    what: str  # DONE or STUCK


@dataclass(frozen=True)
class Summary:
    start: float  # you left
    end: float  # up to when it tells: now
    items: tuple[Item, ...]  # WAITS (who waits longest first), DONE (the latest first), STUCK
    finished: int  # teams and sessions of no team that finished: DONE and not working
    worked: float  # seconds at work in that time, all sessions together
    back: float = 0.0  # you came back: before end, where it is opened later by the key
    marks: tuple[Mark, ...] = ()  # oldest first; a turn that only passed messages on is none


# --- when you were away ------------------------------------------------------------------------------------------------

FILE, SETTING = "away.json", "away_summary"
LINE_FROM, OPEN_FROM = 3600.0, 4 * 3600.0  # seconds away, from which on something is said
FURTHEST = 14 * 86400.0  # seconds back that are looked at, however long you were away: as far as the list goes by itself
GIT_SECONDS = 5  # for one folder; one that takes longer has no commits told
GIT_WAIT = 2.0  # seconds the summary waits for all of them together, once the transcripts are read


def on() -> bool:
    saved = read_json("config.json")
    return not (isinstance(saved, dict) and saved.get(SETTING) is False)


def set_on(wanted: bool) -> bool:
    """False when config.json could not be read or saved: it is as it was. Switched on, it tells of what comes from now on."""
    was = on()
    if not merge_json("config.json", **{SETTING: wanted}):
        return False
    if wanted and not was:
        _keep_shown(time.time())
    return True


def due(start: float, back: float, *, shown: float = 0.0, on: bool = True) -> str:
    """What the time from start to back, which you were away, calls for. shown: when a summary was last shown."""
    if not on or back <= shown or back - start < LINE_FROM:
        return ""
    return OPEN if back - start >= OPEN_FROM else LINE


def absences(here: Iterable[Iterable[float]]) -> list[tuple[float, float]]:
    """The times of LINE_FROM or longer between those you were there, oldest first."""
    out, last = [], None
    for start, end in sorted(tuple(span) for span in here):
        if last is not None and start - last >= LINE_FROM:
            out.append((last, start))
        last = end if last is None else max(last, end)
    return out


class Watch:
    """One for a window. look() and latest() read transcripts: on a thread, and any of these on the same or another."""

    def __init__(self, reader: Reader) -> None:
        self.reader = reader
        self._lock = threading.RLock()
        self._pending: tuple[str, Summary] | None = None
        saved = read_json(FILE)
        shown = saved.get("shown") if isinstance(saved, dict) else None
        # Nothing kept: the first time this runs. What was before it you have seen without it.
        self._shown = float(shown) if isinstance(shown, (int, float)) else None
        self._off = False

    def look(self, snap: DashSnapshot) -> tuple[str, Summary | None]:
        """(what is due now, what it tells), after each reading of the store. The same again until shown() is called."""
        fronts, front = self.reader.fronts()
        if not self.reader.acts:
            return "", None
        with self._lock:
            now = self.reader.clock()
            off = not on()
            if off != self._off or self._shown is None:
                self._off, self._pending = off, None
                self._note(now)  # what passed while it was off is not told once it is on
            if off or not front:
                return "", None
            if self._pending is not None:
                return self._pending
            if not _away(snap, fronts, now, self._shown, deep=False):
                return "", None
            start, back = _away(snap, fronts, now, self._shown) or (now, now)
            how = due(start, back, shown=self._shown)
            told = summary(snap, start, now, back, notes=_notes()) if how else None
            if told is None or not told.items:
                self._note(now)  # nothing came of it: not read again
                return "", None
            self._pending = how, told
            return self._pending

    def shown(self) -> None:
        """Bit has said its line, or the summary is open: this time away is dealt with."""
        with self._lock:
            self._pending = None
            self._note(self.reader.clock())

    def latest(self, snap: DashSnapshot) -> Summary:
        """From when you last left for LINE_FROM or longer till now, said before or not. No items: nothing came of it, or
        (back is 0.0 then) no such time is known."""
        fronts, _ = self.reader.fronts()
        with self._lock:
            now = self.reader.clock()
            away = _away(snap, fronts, now)
            return summary(snap, away[0], now, away[1], notes=_notes()) if away is not None else Summary(now, now, (), 0, 0.0)

    def _note(self, now: float) -> None:
        self._shown = now
        _keep_shown(now)


def _keep_shown(now: float) -> None:
    try:
        write_json(FILE, {"shown": now}, indent=None)
    except OSError:
        pass  # said again by the next window at worst


def _away(snap: DashSnapshot, fronts: list[list[float]], now: float, shown: float | None = None, deep: bool = True) -> tuple[float, float] | None:
    """The last time away. With `shown`: of those that ended after it, the last one of OPEN_FROM or longer, else the last.
    The list knows of a session's last prompt alone; the ones before it stand in its transcript, read only where they can
    matter. Not deep: they are not looked at, and what comes back may be no time away at all."""
    if not fronts:
        return None  # when you were there is not known
    floor = now - FURTHEST
    fronts = [[max(a, floor), max(b, floor)] for a, b in fronts]
    read: dict[str, tuple[float, list[float]]] = {}  # session -> from when on it was read, when you wrote to it
    listed = _prompted(snap)
    while True:
        spans = [*fronts, *([at, at] for at in (*listed, *(at for _, ats in read.values() for at in ats)))]
        found = [(a, b) for a, b in absences(s for s in spans if fronts[0][0] <= s[0] <= now) if shown is None or b > shown]
        if not found:
            return None
        away = found[-1]
        if shown is not None:
            away = next((one for one in reversed(found) if one[1] - one[0] >= OPEN_FROM), away)
        fresh = [s for s in _active(snap, away[0]) if read.get(s.session_id, (now, []))[0] > away[0]]
        if not fresh or not deep:
            return away
        for session in fresh:
            trace = _trace(session, away[0])
            read[session.session_id] = away[0], [*trace.you, *trace.here] if trace is not None else []


def _notes() -> list[inbox.Note]:
    from . import inbox

    try:
        return inbox.notes()
    except OSError:
        return []


def _prompted(snap: DashSnapshot) -> list[float]:
    """When you last wrote to each session, by the list."""
    return [s.prompt_at.timestamp() for s in list(snap.sessions.values())
            if s.prompt_at is not None and s.entrypoint in ("", "cli") and not hourtrace.ours(s.last_prompt)]


# --- what came of it ---------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Did:
    """What one session did in that time."""

    session: Session
    ends: tuple[float, ...] = ()  # when it finished something
    worked: float = 0.0
    fault: float = 0.0  # when such an error stopped it, with nothing after; 0.0: none did
    committed: tuple[tuple[float, float], ...] = ()  # from when to when it ran a git commit

    @property
    def ended(self) -> float:
        """When it last finished something; 0.0: it did not."""
        return self.ends[-1] if self.ends else 0.0


def _active(snap: DashSnapshot, start: float) -> list[Session]:
    """The sessions that may have done something since: closed ones too, not the ones you hid or a tool began."""
    return [s for sid, s in list(snap.sessions.items()) if sid not in snap.hidden and s.entrypoint in ("", "cli")
            and (s.exit is Exit.RUNNING or s.last_active.timestamp() >= start)]


def _trace(session: Session, start: float) -> hourtrace.Trace | None:
    path = lasthour.transcript(session)
    try:
        if path is None or path.stat().st_mtime < start:
            return None
        trace = hourtrace.Trace(path, session.cli, start)
        trace.read()
    except OSError:
        return None
    return trace


def _did(session: Session, start: float, end: float) -> _Did:
    trace = _trace(session, start)
    if trace is None:
        return _Did(session)
    # A turn that only answered another session's message finished nothing: one you asked for did, and one that called for
    # something. began: where it stopped halfway and went on (the limit, a silence), the turn's first part.
    counts, worked, began = sorted((*trace.you, *trace.works())), 0.0, None
    ends = []
    for n, turn in enumerate(trace.turns):
        if turn.state != WORKING:
            continue
        till = turn.end if turn.end is not None else end if lasthour.state_now(session) == WORKING else trace.last
        worked += max(0.0, min(till, end) - max(turn.start, start))
        after = trace.turns[n + 1] if n + 1 < len(trace.turns) else None
        broke = turn.end in trace.faults or (after is not None and after.state != WORKING and after.start == turn.end)
        began = turn.start if began is None else began
        if turn.over and not broke:
            if start <= turn.end <= end and bisect_left(counts, began - 1) < bisect_right(counts, turn.end):
                ends.append(turn.end)
            began = None
    last = trace.turns[-1] if trace.turns else None
    fault = last.end if last is not None and last.end in trace.faults and start <= last.end <= end else 0.0
    return _Did(session, tuple(ends), worked, fault, tuple((a, b) for a, b in trace.committed() if start <= b <= end))


def _waits(session: Session, start: float) -> tuple[float, str] | None:
    """(since when, the question or what it needs your OK for), of one that has come to need you since start."""
    if not needs_attention(session):
        return None
    at = (session.since or session.last_active).timestamp()
    return (at, session.asks or session.last_action) if at >= start else None


def _stuck(did: _Did, start: float, armed: Mapping[str, datetime]) -> tuple[float, str] | None:
    """(since when, why), of one that stopped before it was done. What no record tells is not guessed at: of a Codex or
    Antigravity session nobody knows how its process went."""
    session = did.session
    at = (session.since or session.last_active).timestamp() if session.exit is Exit.RUNNING else session.last_active.timestamp()
    if at < start:
        return None
    if at_limit(session):
        if session.session_id in armed:
            return None  # it goes on by itself
        ahead = session.resets is not None and session.resets > datetime.now() and not session.signed_in_again
        return at, f"At a usage limit until {lifts(session.resets)}" if ahead else "Stopped at a usage limit, which has lifted"
    if session.status is Status.DROPPED:
        return at, "The connection to the API dropped"
    if session.status is Status.ERROR or did.fault:
        return did.fault or at, "Stopped by an error of the API"
    if session.exit is not Exit.RUNNING and session.exit is not Exit.UNKNOWN and session.status is Status.CUT_OFF:
        return at, "Closed while it was still at work"
    return None


def summary(snap: DashSnapshot, start: float, end: float, back: float = 0.0, *, notes: Iterable[inbox.Note] = ()) -> Summary:
    """What the sessions did from start to end. Reads the transcripts of those that were at work since: seconds, at most."""
    start = max(start, end - FURTHEST)
    armed = getattr(snap, "armed", {})
    active = _active(snap, start)
    did, git = {}, _Commits(start, end)
    for session in active:  # one after another: at once they would hold up the window, not be faster
        one = did[session.session_id] = _did(session, start, end)
        git.ask(one)
    git.wait()
    whose, called = {}, {}
    for state in snap.team_states.values():
        for member in state.team.members:
            called[state.team.session_name(member)] = state, member
            if (session := state.sessions.get(member.name)) is not None:
                whose[session.session_id] = state, member
    for session in active:  # an earlier session of a member, handed over since: the team's too
        if session.session_id not in whose and session.title in called:
            whose[session.session_id] = called[session.title]

    items: list[Item] = []
    waiting: set[str] = set()

    def waits(sid: str, session: Session | None, at: float, words: str, who: str = "", team: str = "", cwd: str = "") -> None:
        if sid in whose:
            who, team = whose[sid][1].name, whose[sid][0].team.name
        elif session is not None:
            who = session.title
        waiting.add(sid)
        items.append(Item(WAITS, (sid,), who, session.project if session is not None else Path(cwd).name, team, words, at))

    for session in active:
        if found := _waits(session, start):
            waits(session.session_id, session, *found)
    asking = set(waiting)  # these are halfway; one that only left a note may have finished what it did
    for note in notes:  # newest first: one a session
        if note.kind == "needs" and not note.away and start <= note.at <= end and note.session_id not in waiting | snap.hidden:
            waits(note.session_id, snap.sessions.get(note.session_id), note.at, " ".join(note.words.split()), note.who, note.team, note.cwd)

    teams: dict[str, list[_Did]] = {}
    for sid, one in did.items():
        if sid in whose:
            teams.setdefault(whose[sid][0].team.name, []).append(one)
            continue
        session = one.session
        if sid in asking or lasthour.state_now(session) == WORKING:
            continue
        if stuck := _stuck(one, start, armed):
            items.append(Item(STUCK, (sid,), session.title, session.project, "", stuck[1], stuck[0]))
        elif one.ended:
            items.append(Item(DONE, (sid,), session.title, session.project, "", session.closing, one.ended, git.made([one])))
    for name, members in teams.items():
        items += _team(name, members, whose, start, git, armed)
    rank = {WAITS: 0, DONE: 1, STUCK: 2}
    items.sort(key=lambda i: (rank[i.what], -i.at if i.what == DONE else i.at, i.name))
    # A mark has its line below: none for one that stopped and went on, or finished something and is at work again.
    told = {what: {sid for i in items if i.what == what for sid in i.sessions} for what in (DONE, STUCK)}
    current = {s.session_id for state in snap.team_states.values() for s in state.sessions.values() if s is not None}
    marks = []
    for sid, one in did.items():
        team = whose[sid][0].team.name if sid in whose else ""
        halt = _stuck(one, start, armed) if sid in told[STUCK] and (sid not in whose or sid in current) else None
        marks += [Mark(at, sid, team or one.session.title, team, DONE) for at in one.ends if sid in told[DONE]]
        marks += [Mark(halt[0], sid, team or one.session.title, team, STUCK)] if halt is not None else []
    marks.sort(key=lambda m: (m.at, m.session, m.what))
    return Summary(start, end, tuple(items), sum(i.what == DONE and not i.working for i in items),
                   sum(one.worked for one in did.values()), back, tuple(marks))


def _team(name: str, members: list[_Did], whose: Mapping, start: float, git: _Commits, armed: Mapping[str, datetime]) -> list[Item]:
    """A team's one line, or none."""
    state = whose[members[0].session.session_id][0]
    lead = state.team.lead.name if state.team.lead is not None else ""

    def who(one: _Did) -> str:
        return whose[one.session.session_id][1].name

    members = sorted(members, key=lambda one: (who(one) != lead, -one.ended))
    ids, project = tuple(one.session.session_id for one in members), Path(state.team.cwd).name
    working = any(lasthour.state_now(one.session) == WORKING for one in members)
    if not working:
        current = {s.session_id for s in state.sessions.values() if s is not None}  # one handed over is no longer stuck
        for one in members:
            if one.session.session_id in current and (stuck := _stuck(one, start, armed)):
                return [Item(STUCK, ids, name, project, name, f"{who(one)}: {stuck[1]}", stuck[0])]
    made = git.made(members)
    ended = max(one.ended for one in members)
    if not ended and not made:
        return []
    if not ended:
        ended = max(b for one in members for _, b in one.committed)
    # The lead's word for all of them; where it has said nothing since, the one's that finished last.
    speaks = next((one for one in members if who(one) == lead and one.ended), None) or max(members, key=lambda one: one.ended)
    return [Item(DONE, ids, name, project, name, speaks.session.closing if speaks.ended else "", ended, made, working)]


class _Commits:
    """How many commits sessions made from start to end: those git has from the moments they ran git commit, on any branch,
    so that nobody else's in the same folder, nor what a pull or a rebase brought, is taken for theirs. Git is asked once a
    folder, beside the reading of the transcripts: a big repository takes it most of a second."""

    def __init__(self, start: float, end: float) -> None:
        self.start, self.end = start, end
        self.git = shutil.which("git")
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tabmancer-commits")
        self.logs: dict[str, Future[list[tuple[str, int]]]] = {}  # by folder

    def ask(self, one: _Did) -> None:
        if self.git and one.committed and one.session.cwd and (key := folder_key(one.session.cwd)) not in self.logs:
            self.logs[key] = self.pool.submit(self._log, one.session.cwd)

    def wait(self) -> None:
        """For GIT_WAIT at most: what is not told by then is not counted."""
        wait(self.logs.values(), timeout=GIT_WAIT)
        self.logs = {key: log for key, log in self.logs.items() if log.done()}
        self.pool.shutdown(wait=False, cancel_futures=True)

    def made(self, did: Iterable[_Did]) -> int:
        """By these together."""
        found = set()
        for one in did:
            if one.committed and one.session.cwd and (log := self.logs.get(folder_key(one.session.cwd))) is not None:
                found |= {commit for commit, at in log.result() if any(a - 1 <= at <= b + 1 for a, b in one.committed)}  # git keeps whole seconds
        return len(found)

    def _log(self, folder: str) -> list[tuple[str, int]]:
        try:
            told = subprocess.run([self.git, "--no-optional-locks", "-C", folder, "log", "--exclude=refs/stash", "--exclude=refs/remotes/*",
                                   "--all", "--no-merges", "--format=%H %ct", f"--since={int(self.start) - 1}", f"--until={int(self.end) + 1}"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=GIT_SECONDS, check=False,
                                  stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return []
        rows = (line.split() for line in told.stdout.splitlines()) if told.returncode == 0 else ()
        return [(row[0], int(row[1])) for row in rows]


# --- the strip of hours -----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Column:
    start: float
    end: float
    marks: tuple[Mark, ...]  # oldest first; of one session's DONEs in it only the last


@dataclass(frozen=True)
class Strip:
    step: int  # hours a column stands for
    columns: tuple[Column, ...]  # COLUMNS at most, from the one you left in to now; those where nothing happened too


COLUMNS = 12


def strip(told: Summary, zone: tzinfo | None = None) -> Strip:
    """The summary's marks by the hours of the clock on the wall (zone: another than this computer's). A column begins at a
    full hour that its step divides, counted from midnight, however long the night was: where the clocks go back it is an
    hour longer, where they go forward one that is not there is left out."""
    if not 0 < told.start <= told.end:  # a broken clock's, or none known
        return Strip(1, ())
    try:
        first, last = (datetime.fromtimestamp(at, zone).date() for at in (told.start, told.end))
        # From the first step that could do: COLUMNS of it, and the hour a night may be longer by, reach from start to end.
        # Of days it is that one or one of the next two, so that this ends, and is quick, however far apart the two are.
        hours, whole = (told.end - told.start) / 3600, max(1, (last - first).days // COLUMNS)
        for step in [s for s in (1, 2, 3, 4, 6, 12) if hours <= s * COLUMNS + 1] + [24 * n for n in range(whole, whole + 3)]:
            apart = max(1, step // 24)
            days = [first + timedelta(days=n) for n in range(0, (last - first).days + apart + 1, apart)]
            edges = sorted({datetime(day.year, day.month, day.day, hour, tzinfo=zone).timestamp() for day in days for hour in range(0, 24, min(step, 24))})
            spans = [(a, b) for a, b in itertools.pairwise(edges) if b > told.start and (a < told.end or a <= told.start)]
            if len(spans) <= COLUMNS:
                break
    except (OSError, OverflowError, ValueError):  # a time no calendar has
        return Strip(1, ())
    columns = []
    for a, b in spans:
        within = [m for m in told.marks if a <= m.at < b or (m.at == b == told.end)]
        latest = {m.session: m for m in within if m.what == DONE}
        columns.append(Column(a, b, tuple(m for m in within if m.what != DONE or latest[m.session] is m)))
    return Strip(step, tuple(columns))
