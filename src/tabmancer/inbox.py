"""The inbox: short notes to you from your sessions, that stay until you have dealt with them.

A note is LEFT by a session on purpose while it works on, or READ by tabmancer off the end of a turn (left False). It
does nothing by itself: its words are plain text, whatever they hold.

One small file a note, <tabmancer's folder>/inbox/<id>.json, written whole and renamed. Whoever changes any of them holds
one lock (config.locked), so a session that leaves a note and the window that marks one read never undo each other.
Notes go after KEEP days.

For the window: notes() (cheap enough for each reading of the sessions), stamp() to see that something changed,
mark_read(), put_away(), bring_back(). No Qt here."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import time
import unicodedata
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from . import config

FOLDER = "inbox"
NEEDS, TELLS = "needs", "tells"  # it needs something of you, or you should know something
KINDS = (NEEDS, TELLS)
MOST = 600  # letters of a note
AN_HOUR = 10  # notes one session can leave in one: what comes on top joins its last
HOUR = 3600.0
KEEP = 14 * 86_400.0
JOINS = "\u200d"  # inside an emoji: the one sign without a shape that stays
ID = re.compile(r"[0-9a-z-]{8,64}")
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
    read: bool = False
    away: bool = False


_FIELDS = {f.name: f.type for f in fields(Note)}
_seen: dict[Path, tuple[tuple[int, int], Note | None]] = {}  # a file as it was -> what it held


def folder() -> Path:
    return config.config_dir() / FOLDER


def plain(words: str) -> str:
    """The words as they are kept: no escapes, no signs that do not show or turn the text round, no long gaps."""
    lines = []
    for line in re.split(r"\r\n?|[\n\u2028\u2029]", _ESCAPES.sub("", words)):
        shown = "".join(" " if c.isspace() else c for c in line
                        if c.isspace() or c == JOINS or unicodedata.category(c)[0] != "C")
        lines.append(" ".join(shown.split()))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def clip(words: str, most: int = MOST) -> str:
    return words if len(words) <= most else words[:most - 1].rstrip() + "…"


# --- reading -----------------------------------------------------------------------------------------------

def stamp() -> int:
    """Another number whenever a note came, changed or went; 0 without any. One look at the folder."""
    try:
        return folder().stat().st_mtime_ns
    except OSError:
        return 0


def notes() -> list[Note]:
    """All that are kept, the ones put away too, newest first."""
    here, oldest, found = folder(), time.time() - KEEP, {}
    try:
        entries = [e for e in os.scandir(here) if e.name.endswith(".json")]
    except OSError:
        entries = []
    for entry in entries:
        path = Path(entry.path)
        try:
            info = os.stat(path)
        except OSError:
            continue  # gone, or being replaced: the next look has it
        mark = (info.st_mtime_ns, info.st_size)
        kept = _seen.get(path)
        if kept is None or kept[0] != mark:
            try:
                kept = (mark, _note(json.loads(path.read_text(encoding="utf-8")), path.stem))
            except ValueError:
                kept = (mark, None)
            except OSError:
                pass  # held for a moment: as it was, and the next look reads it
        if kept is not None:
            found[path] = kept
    for path in [p for p in _seen if p not in found]:
        del _seen[path]
    _seen.update(found)
    return sorted((note for _, note in found.values() if note is not None and note.at >= oldest),
                  key=lambda note: (note.at, note.id), reverse=True)


def unread(among: Iterable[Note] | None = None) -> int:
    """How many you have not looked at, of those not put away."""
    return sum(not (note.read or note.away) for note in (notes() if among is None else among))


def _note(data: object, name: str) -> Note | None:
    """A file's note; None for anything that is none, so that one broken file costs only itself."""
    if not isinstance(data, dict) or data.get("id") != name or not ID.fullmatch(name):
        return None
    given = {key: value for key, value in data.items() if key in _FIELDS}
    kinds = {"str": str, "bool": bool, "float": (int, float)}
    if any(not isinstance(value, kinds[_FIELDS[key]]) for key, value in given.items()) or isinstance(given.get("at"), bool):
        return None
    try:
        note = Note(**given)
    except TypeError:  # a part of it is not there
        return None
    words = clip(plain(note.words))
    return replace(note, words=words) if words and note.kind in KINDS else None


# --- changing ----------------------------------------------------------------------------------------------

def leave(words: str, kind: str = NEEDS, *, session_id: str = "", who: str = "", team: str = "", cli: str = "claude",
          cwd: str = "", left: bool = True, key: str = "", at: float | None = None) -> Note:
    """Keep a note and return it as it is kept. The same words again, while the first ones are not put away, are that
    note; past AN_HOUR in an hour they join the session's last. key: what a note was read off (a turn): one note for
    it ever, however many windows read it. ValueError: no words, or no such kind. OSError: it could not be kept."""
    said = plain(words)
    if not said:
        raise ValueError("The note is empty.")
    if kind not in KINDS:
        raise ValueError(f"No such kind of note: {kind}. One of: {', '.join(KINDS)}.")
    said, now = clip(said), time.time() if at is None else at
    with config.locked(FOLDER):
        _tidy()
        kept = notes()
        if key:
            called = "r-" + hashlib.sha256(f"{session_id}\n{key}".encode("utf-8", "replace")).hexdigest()[:24]
            if (before := next((note for note in kept if note.id == called), None)) is not None:
                return before
        else:
            called = f"{int(now * 1000):013d}-{uuid.uuid4().hex[:8]}"
        own = [note for note in kept if note.left and left and (note.session_id, note.team, note.who) == (session_id, team, who)]
        if (same := next((note for note in own if note.words == said and not note.away), None)) is not None:
            if kind == NEEDS and same.kind != NEEDS:
                same = replace(same, kind=NEEDS, read=False)
                _write(same)
            return same
        lately = [note for note in own if now - note.at < HOUR]
        if len(lately) >= AN_HOUR:
            last = lately[0]
            before = clip(last.words, max(0, MOST - len(said) - 1)) if len(said) < MOST - 1 else ""
            note = replace(last, words=f"{before}\n{said}".strip(), kind=NEEDS if NEEDS in (kind, last.kind) else TELLS,
                           read=False, away=False)
        else:
            note = Note(called, now, session_id, who, team, cli, cwd, said, kind, left)
        _write(note)
    return note


def mark_read(ids: Iterable[str], tries: int | None = None) -> bool:
    """tries: config.UI_TRIES on a UI thread. False: some could not be changed, and are as they were."""
    return _change(ids, tries, read=True)


def put_away(ids: Iterable[str], tries: int | None = None) -> bool:
    """Dealt with: it is read then too."""
    return _change(ids, tries, read=True, away=True)


def bring_back(ids: Iterable[str], tries: int | None = None) -> bool:
    return _change(ids, tries, away=False)


def _change(ids: Iterable[str], tries: int | None, **to: bool) -> bool:
    wanted = {ids} if isinstance(ids, str) else set(ids)
    if not wanted:
        return True
    try:
        with config.locked(FOLDER, tries):
            for note in notes():
                if note.id in wanted and (new := replace(note, **to)) != note:
                    _write(new)
    except OSError:
        return False
    return True


def _write(note: Note) -> None:
    config.write_json(f"{FOLDER}/{note.id}.json", asdict(note))


def _tidy() -> None:
    """What is past its days goes, and what a writer that died left half written."""
    now = time.time()
    with contextlib.suppress(OSError):
        for entry in list(os.scandir(folder())):
            old = KEEP if entry.name.endswith(".json") else HOUR if entry.name.endswith(".tmp") else None
            with contextlib.suppress(OSError):
                if old is not None and now - entry.stat().st_mtime > old:
                    os.unlink(entry.path)
