"""The last hour of the open sessions, for Live: what each did from when to when, what it ran, how long it waited for
you, when you wrote to it, who told whom something, and what happened while you were away. No drawing and no Qt here.

Times are epoch seconds. Nothing is made up: what is not known is told as work or left out, and says so (known).
Everything handed out is frozen and compares by what it holds, so a lane that has not changed is equal to the one
before and need not be drawn anew: what goes on has no end (None), not the time it was read."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

WORKING, NEEDS, ASKS, WAITING, LIMIT = "working", "needs", "asks", "waiting", "limit"
STATES = (WORKING, NEEDS, ASKS, WAITING, LIMIT)  # at work; needs your OK; asks a question; your turn; at a usage limit
OK, FAILED = "ok", "failed"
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
    ended: str = ""  # OK, FAILED, or "": it still runs, or how it ended is not known


@dataclass(frozen=True)
class Lane:
    """One open session's time."""

    session: str
    cli: str = "claude"
    stretches: tuple[Stretch, ...] = ()  # in time's order, none over another
    acts: tuple[Act, ...] = ()  # in time's order
    you: tuple[float, ...] = ()  # when you wrote to it, or answered it
    since: float = 0.0  # from when on it is known: Hour.start, or when the session began, where that is later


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
    still: bool = True  # it stands so now; False: over again by itself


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
