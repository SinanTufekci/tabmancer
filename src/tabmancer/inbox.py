"""The inbox: short notes to you from your sessions, that stay until you have dealt with them.

A note is LEFT by a session on purpose while it works on, or READ by tabmancer off the end of a turn (left False). It
does nothing by itself: its words are plain text, whatever they hold.

One small file a note, <tabmancer's folder>/inbox/<id>.json, written whole and renamed. What you did with it is said by
empty files beside it (<id>.read, <id>.away, <id>.asked: its session was sent ask_me() or decide(),
<id>.back: brought back by you), so two windows and the sessions that write never undo each other. A note
goes KEEP days after you put it away; one you did not put away stays, but with more than STAY of them the oldest are
put away by themselves.

take() makes notes of what the sessions read last hold for you (Session.for_you), at each reading of them.

For the window: notes(), cheap enough for each reading of the sessions, mark_read(), put_away(), bring_back(), and for many at once ask_me()
and decide(), what is sent, and mark_asked(), once it was. No Qt here."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING

from . import asks, config, settle

if TYPE_CHECKING:
    from .sessions import Session
    from .teams import TeamState

FOLDER = "inbox"
SETTING = "inbox_questions"  # config.json: what a turn ended by asking is listed in the inbox too
NEEDS, TELLS = asks.NEEDS, asks.TELLS  # it needs something of you, or you should know something
KINDS = (NEEDS, TELLS)
CACHE_WARM = 3600  # seconds a session's context stays in the prompt cache after its last use, at most
MOST = 600  # letters of a note
AN_HOUR = 10  # notes one session can leave in one; what comes on top shares one note a kind, with the newest words
HOUR = 3600.0
KEEP = 14 * 86_400.0
SETTLES = 10  # seconds without a word after which an idle session is taken to be at the end of its turn
ASKED = HOUR  # seconds a note stays asked for (Note.asked) when nothing comes of it; then it waits for you again
STAY = 200  # notes not put away
TICK = 100_000_000  # nanoseconds: a file's time moves in steps (4 to 16 ms), so two writings within one look alike
OVER = "m-"  # how the id of a shared one begins
JOINS = "\u200c\u200d"  # signs without a shape that stay: Persian needs the one, an emoji the other
UNSEEN = ("Cc", "Cf", "Cs")  # the rest of those: controls, what turns the text round, half a letter
ID = re.compile(r"[0-9a-z][0-9a-z-]{7,63}")
_OURS = re.compile(rf"({ID.pattern})\.(?:json|(?:\d+\.)?(?:read|away|asked|back)|in|json\.\d+\.tmp)")
_ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|.)")  # a terminal's colours and titles


@dataclass(frozen=True)
class Note:
    id: str
    at: float  # epoch seconds
    session_id: str
    who: str  # its session's name, or its member's
    team: str
    cli: str
    cwd: str
    words: str
    kind: str = NEEDS
    left: bool = True  # by the session itself; False: read off the end of its turn
    more: int = 0  # so many came before it in the same hour, and gave way to its words
    read: bool = False
    away: bool = False
    asked: float = 0.0  # when its session was told to ask you (ask_me) or to decide itself; 0: not, or ASKED ago
    press: str = ""  # which message that was, its number in it, and "decide" for the second of the two
    back: bool = False  # brought back by you: never put away by itself again

    @property
    def waits(self) -> bool:
        """Whether it still waits for you: what is counted, and calls you while it is not read."""
        return self.kind == NEEDS and not (self.away or self.asked)

    @property
    def mark(self) -> str:
        """How the files beside it begin. A shared one's say which words you saw: newer ones are unread again."""
        return f"{self.id}.{self.more}" if self.more else self.id


_TYPES = {f.name: {"str": str, "bool": bool, "int": int, "float": (int, float)}[str(f.type)] for f in fields(Note)}
# a file as it was (None: written a moment ago, read again next time) -> what it held; replaced, never changed
_seen: dict[str, tuple[tuple[int, int] | None, Note | None]] = {}
_presses: dict[str, tuple[float, str]] = {}  # an .asked file's time and what it held
_shown: dict[str, Note] = {}  # what notes() gave last: what you marked is what you saw


def folder() -> Path:
    return config.config_dir() / FOLDER


def plain(words: str) -> str:
    """The words as they are kept: no escapes, no signs that do not show or turn the text round, no long gaps."""
    lines = []
    for line in re.split(r"\r\n?|[\n\u2028\u2029]", _ESCAPES.sub("", words[:20 * MOST])):
        shown = "".join(" " if c.isspace() else c for c in line
                        if c.isspace() or c in JOINS or unicodedata.category(c) not in UNSEEN)
        lines.append(" ".join(shown.split()))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def clip(words: str, most: int = MOST) -> str:
    """At most so many letters, cut behind a word where there is one, never inside an accent or an emoji."""
    if len(words) <= most:
        return words
    cut = most - 1
    if (space := max(words.rfind(" ", 0, cut + 1), words.rfind("\n", 0, cut + 1))) > cut - 40:
        cut = max(space, 1)
    while cut > 1 and (words[cut] in JOINS or words[cut - 1] in JOINS or unicodedata.category(words[cut])[0] == "M"
                       or "\U0001f3fb" <= words[cut] <= "\U0001f3ff" or _in_a_flag(words, cut)):
        cut -= 1
    return words[:cut].rstrip() + "…"


def _in_a_flag(words: str, at: int) -> bool:
    """A flag is two letters of its own kind: whether `at` lies between them."""
    before = at
    while before and "\U0001f1e6" <= words[before - 1] <= "\U0001f1ff":
        before -= 1
    return "\U0001f1e6" <= words[at] <= "\U0001f1ff" and (at - before) % 2 == 1


# --- reading -----------------------------------------------------------------------------------------------

def notes() -> list[Note]:
    """All that are kept, the ones put away too, newest first. A file is read again only when it has changed, and one
    that is no note is passed over."""
    global _shown
    try:
        out = _look()
    except OSError:
        out = []
    _shown = {note.id: note for note in out}
    return out


def _look() -> list[Note]:
    """OSError: the folder cannot be listed."""
    global _seen
    files, marks, found, asked = [], set(), {}, {}
    with os.scandir(str(folder())) as entries:
        for entry in entries:
            if entry.name.endswith(".json"):
                files.append(entry)
            else:
                marks.add(entry.name)
                if entry.name.endswith(".asked"):
                    with contextlib.suppress(OSError, ValueError):
                        asked[entry.name[:-6]] = _pressed(entry)
    before = _seen
    for entry in files:
        try:
            info = entry.stat()
            as_it_was = (info.st_mtime_ns, info.st_size)
            kept = before.get(entry.path)
            if kept is None or kept[0] != as_it_was:
                settled = time.time_ns() - info.st_mtime_ns > TICK  # else it can change once more and look the same
                kept = (as_it_was if settled else None, _note(entry.path, entry.name[:-5]))
        except OSError:  # held or replaced just now: as it was, and the next look reads it
            kept = before.get(entry.path)
        if kept is not None:
            found[entry.path] = kept
    _seen = found
    out = [replace(note, read=f"{note.mark}.read" in marks, away=f"{note.mark}.away" in marks,
                   asked=asked[note.mark][0] if note.mark in asked else 0.0, press=asked[note.mark][1] if note.mark in asked else "",
                   back=f"{note.mark}.back" in marks)
           for _, note in found.values() if note is not None]
    return sorted(out, key=lambda note: (note.at, note.id), reverse=True)


def _pressed(entry: os.DirEntry) -> tuple[float, str]:
    """Note.asked and Note.press, off its file."""
    at = entry.stat().st_mtime
    known = _presses.get(entry.path)
    if known is None or known[0] != at or not known[1]:
        with open(entry.path, encoding="utf-8") as file:
            known = _presses[entry.path] = at, file.read(40)
    return at if time.time() - at < ASKED else 0.0, known[1]


def _note(path: str, name: str) -> Note | None:
    """A file's note; None for anything that is none. OSError: it cannot be read now."""
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("id") != name or not ID.fullmatch(name) or data.get("kind") not in KINDS:
        return None
    given = {key: value for key, value in data.items() if key in _TYPES}
    if not all(isinstance(value, _TYPES[key]) and (isinstance(value, bool) == (_TYPES[key] is bool))
               for key, value in given.items()):
        return None
    try:
        note = Note(**given)
    except TypeError:  # a part of it is not there
        return None
    words = clip(plain(note.words))
    return replace(note, words=words) if words and _is_time(note.at) else None


def _is_time(at: float) -> bool:
    return 0 <= at < 1e11  # not milliseconds


def questions_listed() -> bool:
    saved = config.read_json("config.json")
    return isinstance(saved, dict) and saved.get(SETTING) is True


def list_questions(wanted: bool) -> bool:
    """False when config.json could not be read or saved: it is as it was."""
    return config.merge_json("config.json", **{SETTING: wanted})


# --- leaving one -------------------------------------------------------------------------------------------

def leave(words: str, kind: str = NEEDS, *, session_id: str = "", who: str = "", team: str = "", cli: str = "claude",
          cwd: str = "", left: bool = True, key: str = "", at: float | None = None) -> Note:
    """Keep a note and return it as it is kept. The same words again, while the first ones are not put away, are that
    note, unread and new again where you read it and it is an hour old. Past AN_HOUR in an hour its words take the place
    of the last one's in a note they share (more says of how many), or begin one. key: what a note was read off (a
    reply's own id, no other in the world has it): one note for it ever, however many windows read it. ValueError: no words, no such kind, no such time.
    OSError: it could not be kept, and is not."""
    said = clip(plain(words))
    now = time.time() if at is None else at
    if not said:
        raise ValueError("The note is empty.")
    if kind not in KINDS:
        raise ValueError(f"No such kind of note: {kind}. One of: {', '.join(KINDS)}.")
    if not _is_time(now):
        raise ValueError(f"No such time: {now}.")
    session_id, who, team, cli = (" ".join(plain(part).split())[:500] for part in (session_id, who, team, cli))
    called = "r-" + hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:24] if key else \
        f"{int(now * 1000):013d}-{uuid.uuid4().hex[:8]}"
    note, here = Note(called, now, session_id, who, team, cli, cwd, said, kind, left), folder()
    here.mkdir(mode=0o700, parents=True, exist_ok=True)
    with config.locked(FOLDER):
        kept = _look()
        if key and ((here / f"{called}.json").exists() or (here / f"{called}.in").exists()):
            return next((one for one in kept if one.id == called), note)
        if left:
            own = [one for one in kept if one.left and (one.session_id == session_id if session_id else
                                                        (one.session_id, one.team, one.who) == ("", team, who))]
            lately = [one for one in own if abs(now - one.at) < HOUR]
            same = next((one for one in own if (one.words, one.kind) == (said, kind) and not one.away), None)
            if same is not None and same.read and now - same.at >= HOUR:
                note = replace(same, at=now, read=False)
            elif same is None and len(lately) >= AN_HOUR:
                last = next((one for one in lately if one.id.startswith(OVER) and one.kind == kind and not one.away), None)
                note = replace(note, id=last.id, more=last.more + 1) if last else replace(note, id=OVER + called)
            if same is not None and note.id != same.id:
                _taken(called if key else "")
                return same
            if same is not None:
                for what in ("read", "asked", "back"):
                    (here / f"{note.mark}.{what}").unlink(missing_ok=True)
        data = asdict(note)
        del data["read"], data["away"], data["asked"], data["press"], data["back"]
        config.write_json(f"{FOLDER}/{note.id}.json", data)
        _taken(called if key and note.id != called else "")
        with contextlib.suppress(OSError):
            _tidy([one for one in kept if one.id != note.id], note)
    return note


# (its name, its team or "", whether what its turn ends with is for you); None: no notes of it, no tab shows it
Whose = Callable[["Session"], "tuple[str, str, bool] | None"]
TOLD = "inbox-told.md"  # asks.TOLD, for --append-system-prompt-file
TOLD_BEFORE = "inbox-told-before.md"  # asks.TOLD_BEFORE: a file of its own, as tabs opened together may read either
SINCE = "since"  # a file of the folder: when the first tabmancer with an inbox ran here
_done: set[tuple[str, str]] = set()  # (folder, key): made into a note by this process, or known to be none


def take(sessions: Iterable[Session], whose: Whose, team_states: Mapping[str, TeamState] | None = None) -> None:
    """Notes of what these sessions have for you: the lines they left (asks.left), and what a turn ended with asks of you
    (asks.wanted), of the open ones whose turns end for you. Nothing from before there was an inbox, or from more than
    KEEP ago. What a turn asked is dealt with once you write to that session, or its next turn asks something else.
    And the needs left on purpose that you have answered in a tab since are put away (_settle; team_states: whose lead asks for
    whom). OSError: some could not be kept; the next reading tries them again."""
    sessions, here = list(sessions), str(folder())
    fresh = [s for s in sessions if any((here, row[0]) not in _done for row in s.for_you)]
    try:
        kept = _look()
    except FileNotFoundError:
        kept = []
    asked = [note for note in kept if not note.left]
    waiting = {note.session_id: note for note in asked if not note.away}
    for session in sessions if waiting else ():
        note = waiting.get(session.session_id)
        if note is not None and session.prompt_at is not None and session.prompt_at.timestamp() > note.at:
            _mark([note], "read", "away")
    since = max(_since(), time.time() - KEEP) if fresh else 0.0
    for session in fresh:
        if (named := whose(session)) is None:
            continue
        who, team, ends_for_you = named
        for key, at, kind, words, left in session.for_you:
            if (here, key) in _done:
                continue
            if at >= since and (left or ends_for_you and session.exit.value == "running"):
                before = [] if left else [note for note in asked if note.session_id == session.session_id]
                written = session.prompt_at.timestamp() if session.prompt_at else 0.0  # the same words after it: asked anew
                # left while it worked, and said once more at the end of the same turn
                told = not left and any(note.left and not note.away and note.kind == NEEDS and note.session_id == session.session_id and
                                        written <= note.at <= at and asks.same_matter(note.words, words) for note in kept)
                if not told and not any(note.words == clip(plain(words)) and note.at >= written for note in before):
                    note = leave(words, kind, session_id=session.session_id, who=who, team=team, cli=session.cli, cwd=session.cwd,
                          left=left, key=key, at=at)
                    kept.append(note)
                    _mark([one for one in before if not one.away], "read", "away")
            _done.add((here, key))
    _settle([note for note in kept if note.left and note.kind == NEEDS], {s.session_id: s for s in sessions}, team_states or {})


_unlike: set[tuple[str, str, str]] = set()  # (folder, Note.mark, a row's key): looked at, and not the answer to that note


def _settle(needs: list[Note], sessions: Mapping[str, Session], team_states: Mapping[str, TeamState]) -> None:
    """Of the needs left on purpose: those you answered in their tab, or their lead's, are put away, and those told anew;
    those asked for by a button are put away or wait again as their session says (asks.settled)."""
    waiting = [note for note in needs if not note.away]
    if not waiting:
        return
    if len(_unlike) > 50_000:
        _unlike.clear()
    after = went_on(sessions.values()) if any(
        note.session_id not in sessions or sessions[note.session_id].exit.value != "running" for note in waiting) else {}
    for note in waiting:
        state = team_states.get(note.team) if note.team else None
        lead = state.sessions.get(state.team.lead.name) if state is not None and state.team.lead is not None else None
        own = {s.session_id: s for s in (sessions.get(note.session_id), now_at(note, sessions, team_states, after)) if s is not None}
        others = [] if lead is None or lead.session_id in own else [sessions.get(lead.session_id, lead)]
        if note.press and not note.back and (said := _dealt_with(note, [*own.values(), *others])) is not None:
            if said:
                _mark([note], "read", "away")  # what cannot be marked now is at the next reading
                continue
            if note.asked:
                _asked_no_more([note])
        if not note.back and (_told_anew(note, needs, own, lead) or _answered(note, needs, waiting, own, others)) and not _mark([note], "read", "away"):
            _unlike.clear()  # looked at again at the next reading


def _dealt_with(note: Note, sessions: list[Session]) -> bool | None:
    """What came of a note asked for by a button: True: its session says it is settled; False: its turn is over without
    that, or its tab was closed; None: nothing yet."""
    from . import handover

    press, number, *decides = note.press.split()
    heard = None
    for session in sessions:
        latest = ""  # the message of this inbox that reached it last: what a line without an id is of
        for _key, _at, kind, words in session.answers:
            if kind == "heard":
                latest = words
                heard = session if words == press else heard
            elif kind == "settled":
                called, _, numbers = words.partition(" ")
                if (called or latest) == press and number in numbers.split(",") and not (decides and asks.yours_alone(note.words)):
                    return True
    if heard is None:
        return None if any(s.exit.value == "running" for s in sessions) else False
    if heard.exit.value != "running":
        return False
    # an open one that stopped at a limit or an error only says that it is idle, which it may do a moment before it begins
    over = heard.turn_over or heard.status.value in ("limit", "error", "dropped") or (
        heard.live_state.lower() in handover.IDLE and time.time() - heard.last_active.timestamp() > SETTLES)
    asks_you = any(not left for *_, left in heard.for_you)  # at the turn's end, as one without a dialog does: you answer it yet
    return False if over and not asks_you else None


def _told_anew(note: Note, needs: list[Note], own: Mapping[str, Session], lead: Session | None) -> bool:
    by = {*own, note.session_id} | ({lead.session_id} if lead is not None else set())
    return any(one.at > note.at and one.session_id in by and _first_look(note, one.mark) and settle.told_anew(note.words, one.words)
               for one in needs)


def _answered(note: Note, needs: list[Note], waiting: list[Note], own: Mapping[str, Session], others: list[Session]) -> bool:
    from .hourtrace import ours

    rows, fresh = [], False
    for session in own.values():
        typed = 0
        for key, at, kind, words in session.answers:
            if at <= note.at or kind not in ("dialog", "typed", "replied") or kind != "dialog" and ours(words):
                continue
            typed += 1
            fresh = _first_look(note, key) or fresh
            rows.append((kind, words, kind == "typed" and typed == 1 and not any(
                one is not note and one.session_id == note.session_id and one.at < at for one in waiting)))
    for session in others:
        for key, at, kind, words in session.answers:
            if kind == "dialog" and at > note.at:
                fresh = _first_look(note, key) or fresh
                rows.append((kind, words, False))
    for one in needs:
        if one.at > note.at and (one.session_id in own or one.session_id == note.session_id):
            fresh = _first_look(note, f"{one.mark}+") or fresh
            rows.append(("told", one.words, False))
    return fresh and settle.answered(note.words, rows)


def _first_look(note: Note, key: str) -> bool:
    one = str(folder()), note.mark, key
    if one in _unlike:
        return False
    _unlike.add(one)
    return True


def went_on(sessions: Iterable[Session]) -> dict[str, list[Session]]:
    """The sessions begun by a handover, under the one each took over from."""
    from . import handover

    after: dict[str, list[Session]] = {}
    for session in sessions:
        if session.first_prompt and (old := handover.before(session)):
            after.setdefault(old, []).append(session)
    return after


def now_at(note: Note, sessions: Mapping[str, Session], team_states: Mapping[str, TeamState],
           after: Mapping[str, list[Session]] | None = None) -> Session | None:
    """The session that answers for a note today: the one that left it; when its team was handed over since, the fresh
    member of the same name; when it was handed over itself, the one that took over, however often. None: the fresh team
    has no such member, or the member has not started, or its transcript is gone. after: went_on() of these sessions,
    where many notes are asked about."""
    from . import teams  # it builds on this module

    found = sessions.get(note.session_id)
    state = team_states.get(note.team) if note.team else None
    if state is not None and teams.its_own(state.team, note.at):
        playing = state.sessions.get(note.who)
        made = teams._made(state.team.created)
        if playing is not None or made is not None and note.at < made.timestamp():
            found = playing
    if found is None:
        return None
    after = went_on(sessions.values()) if after is None else after
    line, seen = [found], {found.session_id}
    while fresh := [one for one in after.get(line[-1].session_id, ()) if one.session_id not in seen]:
        line.append(max(fresh, key=lambda one: (one.exit.value == "running", one.last_active)))  # a fork begins as it did
        seen.add(line[-1].session_id)
    return next((one for one in reversed(line) if one.exit.value == "running"), line[-1])


def told_file(words: str = asks.TOLD) -> Path:
    name = TOLD if words == asks.TOLD else TOLD_BEFORE
    path = config.config_dir() / name
    if not path.is_file() or path.read_text(encoding="utf-8") != words:
        config.write_text(name, words)
    return path


def may_tell(session_id: str, words: str = asks.TOLD) -> str:
    """What a session opened now is told of leaving a note: these words, the former ones, or "" for nothing. Its system prompt stands before all it has said, so
    another one has its whole context written into the cache anew. So one opened again is told what it was before (the
    same prompt then), or these words when its cache is cold and nothing is lost: last used over an hour ago. "" is a new one, or
    `claude --continue`, which tabmancer types only where it knows no recent session."""
    from . import sessions

    path = sessions.transcript_path(session_id) if session_id else None
    if path is None:
        return words
    try:
        if time.time() - path.stat().st_mtime > CACHE_WARM:
            return words
        with open(path, "rb") as f:  # what Claude Code last sent before the talk, kept in the transcript
            record = sessions._rfind_record(f, path.stat().st_size, b'"type":"prompt_snapshot"')
    except OSError:
        return ""  # a note less, never a context paid for twice
    given = ((record or {}).get("attachment") or {}).get("systemPrompt")
    said = "\n".join(part for part in given if isinstance(part, str)) if isinstance(given, list) else ""
    return "" if asks.MARK not in said else asks.TOLD_BEFORE if asks.TOLD_BEFORE in said else words


def _since() -> float:
    path = folder() / SINCE
    try:
        said = float(path.read_text(encoding="utf-8"))
        if _is_time(said):
            return said
    except (FileNotFoundError, ValueError):  # the first time, or cut short: begun again
        pass
    folder().mkdir(mode=0o700, parents=True, exist_ok=True)
    now = time.time()
    config.write_text(f"{FOLDER}/{SINCE}", str(now))
    return now


def _taken(called: str) -> None:
    """What this would have been the note of is known, though it has no file of its own."""
    if called:
        (folder() / f"{called}.in").touch()


def _tidy(kept: list[Note], new: Note) -> None:
    """More than STAY: the oldest are put away, those you have read and those that only tell first, never the new one.
    What was put away KEEP ago goes, and what is left of notes that are gone. Files that are not the inbox's stay, and
    so does all of a note that cannot be read just now."""
    staying = sorted((one for one in kept if not one.away), key=lambda one: (not one.read, one.kind == NEEDS, one.at))
    for one in staying[:max(0, len(staying) + 1 - STAY)]:
        with contextlib.suppress(OSError):
            (folder() / f"{one.mark}.away").touch()
    now, here, known = time.time(), folder(), {one.id: one for one in (new, *kept)}
    with os.scandir(here) as found:
        entries = [(entry, name) for entry in found if (name := _OURS.fullmatch(entry.name))]
    there = {name[1] for entry, name in entries if entry.name.endswith(".json")}
    for entry, name in entries:
        one = known.get(name[1])
        with contextlib.suppress(OSError):
            age = now - entry.stat().st_mtime
            if entry.name.endswith((".read", ".away", ".asked", ".back")):
                if name[1] not in there or one is not None and entry.name.rpartition(".")[0] != one.mark:
                    os.unlink(entry.path)  # its note is gone, or has newer words
                elif one is not None and entry.name.endswith(".away") and age > KEEP:
                    for path in (f"{one.id}.json", f"{one.mark}.read", entry.name):
                        (here / path).unlink(missing_ok=True)
            elif entry.name.endswith(".tmp") and age > HOUR or entry.name.endswith(".in") and age > KEEP:
                os.unlink(entry.path)


# --- many at once ------------------------------------------------------------------------------------------

QUOTES = 2_400  # letters of all the notes' words in one message: it may be typed into a tab
LEAST = 80  # ...and of each, at least


class Press(str):
    """What Ask me or You decide sends, and which note has which number in it: for mark_asked(), once it was sent."""

    id: str
    numbers: dict[str, int]  # Note.mark -> its number
    decides: bool


def ask_me(notes: Iterable[Note], cli: str = "claude") -> Press:
    """What is sent to the lead (or a session on its own) so that it asks you all of these at once. cli: whose it is; only
    Claude Code has a dialog to ask in. "" for no notes."""
    how = ("Then ask me all of it now in one question dialog (AskUserQuestion), up to four questions, each with short options and the "
           "one you recommend first. With more, the most pressing ones, then the next dialog. After my answers write"
           if cli == "claude" else
           "Then ask me all of it at the end of this turn, as a numbered list, each with short options and the one you recommend. "
           "After my answers write")
    return _press(notes, False, "I want to decide what is open in one go. These notes wait for me:",
                  f"Leave out what is settled by now and take together what is the same. {how}", "are settled or no longer matter")


def decide(notes: Iterable[Note]) -> Press:
    """What is sent so that it goes on with its own recommendations. "" for no notes."""
    return _press(notes, True, "Decide these for me:",
                  "Go on with what you recommend and tell me in one line each what you chose. That is no leave to release or "
                  "publish, push, delete, spend money, or do what only I can (sign in, give a key, try a phone): leave those undone, "
                  "they stay open. Then write", "you decided or no longer matter")


def _press(notes: Iterable[Note], decides: bool, first: str, how: str, which: str) -> Press:
    these, called = list(notes), uuid.uuid4().hex[:6]
    most = max(LEAST, QUOTES // max(1, len(these)))
    lines = [f'{n}. {note.who + ": " if note.team and note.who else ""}"{clip(" ".join(note.words.replace(chr(34), chr(39)).split()), most)}"'
             for n, note in enumerate(these, 1)]
    press = Press("\n".join([f"{asks.FROM_INBOX} {called}] {first}", *lines, (
        f"{how} a line with the numbers of those that {which}, like this: [inbox settled {called}] 1, 3")]) if these else "")
    press.id, press.numbers, press.decides = called, {note.mark: n for n, note in enumerate(these, 1)}, decides
    return press


# --- what you did with them --------------------------------------------------------------------------------

def mark_read(ids: Iterable[str]) -> bool:
    """You have seen their words as notes() gave them last. False, here and below: some could not be, and are as they
    were."""
    return _mark(_those(ids), "read")


def put_away(ids: Iterable[str]) -> bool:
    """Dealt with: read, too."""
    return _mark(_those(ids), "read", "away")


def bring_back(ids: Iterable[str]) -> bool:
    """They wait for you again, and stay until you put them away yourself."""
    those = _those(ids)
    done = _asked_no_more(those)
    for note in those:
        try:
            (folder() / f"{note.mark}.away").unlink(missing_ok=True)
            if note.left:
                (folder() / f"{note.mark}.back").touch()
        except OSError:
            done = False
    return done


def mark_asked(press: Press) -> bool:
    """It was sent. Its notes wait for you no more (Note.waits), till its session has dealt with it (take) or for ASKED.
    What was pressed before counts no more for them."""
    done = True
    for mark, number in press.numbers.items():
        path = folder() / f"{mark}.asked"
        try:
            if (folder() / f"{mark.partition('.')[0]}.json").exists():
                (folder() / f"{mark}.back").unlink(missing_ok=True)
                path.write_text(f"{press.id} {number}{' decide' * press.decides}", encoding="utf-8")
        except OSError:
            done = False
    return done


def not_asked(ids: Iterable[str]) -> bool:
    """These wait for you again."""
    return _asked_no_more(_those(ids))


def _asked_no_more(those: Iterable[Note]) -> bool:
    """...and a late line that says they are settled still counts."""
    done = True
    for note in those:
        try:
            os.utime(folder() / f"{note.mark}.asked", (0, 0))
        except FileNotFoundError:
            pass
        except OSError:
            done = False
    return done


def _those(ids: Iterable[str]) -> list[Note]:
    wanted = {ids} if isinstance(ids, str) else set(ids)
    known = _shown
    if not wanted <= known.keys():
        known = {note.id: note for note in notes()}
    return [known[one] for one in wanted if one in known]


def _mark(those: Iterable[Note], *what: str) -> bool:
    here, done = folder(), True
    for note in those:
        for one in what:
            try:
                if (here / f"{note.id}.json").exists():
                    (here / f"{note.mark}.{one}").open("x").close()
            except FileExistsError:
                pass
            except OSError:
                done = False
    return done
