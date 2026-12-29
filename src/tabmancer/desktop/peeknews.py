"""What Bit has to say by the clock (desktop.peek): who needs you and for what, and the short notes: all done, a limit
reached, the week ready. No drawing here. Names and what they want stand over other programs there, so they are said
only with Settings ▸ Names at the taskbar on ("names_at_taskbar" in config.json, off unless turned on): how many need
you is said without it."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from .. import viewmodel as VM
from ..config import merge_json, read_json
from ..sessions import NO_WORDS, Session, Status
from . import bitsays
from .listrows import LABELS, SENT
from .panelparts import Face

SETTING = "names_at_taskbar"
MOST = 5  # rows of a list of who needs you
VERBS = {"Edit": "edit", "Read": "read", "Run": "run", "Search": "look for", "Web": "read"}  # LABELS' first words


@dataclass(frozen=True)
class Who:
    """One that needs you: its face, and what it wants in a few words."""

    session: str
    name: str
    cli: str
    tint: str
    state: str  # needs or asks
    words: str
    key: str = ""  # whose marks its face has (facemarks)
    lead: bool = False  # of its team: the captain's hat


@dataclass(frozen=True)
class Say:
    """What stands in a card over Bit: rows of who needs you, or a title and a line; small: the title alone."""

    title: str = ""
    words: str = ""
    rows: tuple[Who, ...] = ()
    foot: str = ""
    tone: str = ""  # its edge
    share: float | None = None  # a bar under its words, this full
    small: bool = False
    kind: str = ""  # what of Bit's speech it is (bitsays)


def names_on() -> bool:
    saved = read_json("config.json")
    return isinstance(saved, dict) and saved.get(SETTING) is True


def set_names(on: bool) -> bool:
    return merge_json("config.json", **{SETTING: on})


def wants(session: Session, fallback: str = "") -> str:
    """What one that needs you wants: 'asks: Auth method', 'wants to run npm test', or fallback ('needs your OK')."""
    if session.asks:
        return "asks you something" if session.asks == NO_WORDS else f"asks: {session.asks}"
    doing = session.last_action
    if session.last_command:
        return f"wants to run {session.last_command}"
    if not doing or SENT.match(doing):
        return fallback or "needs your OK"
    label = LABELS.match(doing)
    return f"wants to {VERBS[label[0].strip()]} {doing[label.end():]}" if label else doing


def wanted(words: str) -> tuple[str, str, bool]:
    """What one wants (wants) in two parts, as Bit's bubble has them: how it is ("asks", "needs your OK") and what for;
    and whether that is a command."""
    for start, how, code in (("asks: ", "asks", False), ("wants to run ", "needs your OK", True)):
        if words.startswith(start):
            return how, words[len(start):], code
    return (words, "", False) if words in ("needs your OK", "asks you something") else ("needs your OK", words, False)


def needing(sessions: Iterable[Session], face_of: Callable[[str], Sequence[Face]], notes: Mapping[str, str] = {}) -> tuple[Who, ...]:
    """Those that need you, each with the face it has in the window (face_of: panelpeople.faces_for). notes: the words of
    those that ask by a note."""
    found = []
    for session in sessions:
        face = next(iter(face_of(session.session_id)), None)
        name, cli = (face.name, face.cli) if face is not None else (session.project, session.cli)
        words = notes.get(session.session_id)
        found.append(Who(session.session_id, name, cli, face.tint if face is not None else "", "asks" if session.asks else "needs",
                         wants(session, face.activity if face is not None else "") if words is None else f"asks: {words}", face.key if face is not None else "",
                         face is not None and face.lead))
    return tuple(found)


def many(count: int) -> str:
    return "1 session needs you" if count == 1 else f"{count} sessions need you"


def needs_say(count: int, whos: Sequence[Who], tone: str, *, names: bool, short: bool) -> Say:
    """Who needs you. short: only the first with how many more; without names, how many alone."""
    if not names or not whos:
        return Say(many(count), tone=tone, small=True, kind=bitsays.NEEDS)
    rows = tuple(whos[:1 if short else MOST])
    more = max(count, len(whos)) - len(rows)
    left = f"and {more} more need{'s' * (more == 1)} you" if more > 0 else ""
    return Say(rows=rows, foot=left if short else left or "Click the robot to open tabmancer", tone=tone, kind=bitsays.NEEDS)


def done_say(finished: int, tone: str) -> Say:
    return Say("All done", "the session at work has finished" if finished == 1 else f"{finished} sessions have finished", tone=tone,
               kind=bitsays.DONE)


def stopped_say(session: Session, tone: str) -> Say:
    """One a usage limit stopped, or that lost its connection."""
    if session.status is Status.DROPPED and not VM.at_limit(session):
        return Say("Connection lost", "a session stopped; open tabmancer to go on", tone=tone)
    when = VM.free_at(session)
    return Say("Usage limit reached", f"it lifts at {VM.lifts(when)}" if when is not None else "a session stopped there", tone=tone, share=1.0)


def rest_say(working: int) -> Say:
    """The pointer on Bit while nobody needs you."""
    return Say(f"{working} at work" if working else "Nobody at work", "nobody needs you")


WEEK = Say("Your week is ready", "click to open your Wrapped", kind=bitsays.TIPS)
