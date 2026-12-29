"""What happened while you were away, told once you are back at tabmancer's window. No drawing and no Qt here.

You are away from when you last had tabmancer's window in front, or wrote to a session, till you do either again. Under
an hour nothing is said; under four Bit says a line; from then on the summary opens by itself, once. No model is asked,
and nothing said is kept: on disk are only when it was last shown (away.json) and whether you want it (config.json).

For the window: one Watch. look() after each reading of the store, on a thread; shown() when it is; latest() for the key."""

from __future__ import annotations

from dataclasses import dataclass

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
class Summary:
    start: float  # you left
    end: float  # up to when it tells: now
    items: tuple[Item, ...]  # WAITS (who waits longest first), DONE (the latest first), STUCK
    finished: int  # teams and sessions of no team that finished: DONE and not working
    worked: float  # seconds at work in that time, all sessions together
    back: float = 0.0  # you came back: before end, where it is opened later by the key
