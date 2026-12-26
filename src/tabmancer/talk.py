"""Who said how much: your messages and words, the sessions' words, the questions of theirs you answered, and the
messages from session to session, by day. For tabmancer Wrapped (wraptell.py) and the history's days (history.py).

Counts only: no word of a prompt or an answer is kept, nor what a message said; of a message, who sent it to whom.

Transcripts are large (gigabytes a month), so each is read once: from where the days asked for begin, found by
halving, to its end; the next time only what was written since. What was found is kept in talk.json."""

from __future__ import annotations

import json
import re
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import BinaryIO

from . import tokens
from .config import read_json, write_json
from .sessions import _is_real_prompt, typed_mid_turn, whole_lines

FILE, FORMAT = "talk.json", 1
# How tabmancer itself starts a member (teams.from_tabmancer, for any team): not your words.
STARTED = re.compile(r"(\[tabmancer:[^\]]*\]\s*)?(You just joined the team |Goal: |You are on the team |You are \S+-\S+ on (the )?team |"
                     r"Read your full team role in |You are resuming your role on team )", re.IGNORECASE)
STAMP = re.compile(rb'"timestamp":\s*"([^"]+)"')
_lock = threading.Lock()


@dataclass
class Talk:
    """A day's, or a session's on that day."""

    yours: int = 0  # your messages
    your_words: int = 0
    their_words: int = 0
    questions: int = 0  # of theirs that you answered
    heard: Counter[str] = field(default_factory=Counter)  # the name of a session -> how many messages came from it

    def add(self, other: Talk) -> None:
        self.yours += other.yours
        self.your_words += other.your_words
        self.their_words += other.their_words
        self.questions += other.questions
        self.heard.update(other.heard)

    def row(self) -> list:
        return [self.yours, self.your_words, self.their_words, self.questions, dict(self.heard)]


def _talk(row: object) -> Talk:
    if not isinstance(row, list) or len(row) != 5 or not isinstance(row[4], dict):
        return Talk()
    counts = [n if isinstance(n, int) and n > 0 else 0 for n in row[:4]]
    return Talk(*counts, Counter({str(name): n for name, n in row[4].items() if isinstance(n, int)}))


def read(first: date) -> dict[str, dict[int, Talk]]:
    """session id -> day -> what was said, from `first` to now, of the sessions whose files are there."""
    with _lock:
        return _read(first)


def _read(first: date) -> dict[str, dict[int, Talk]]:
    begin = datetime.combine(first, time.min).timestamp()
    saved = read_json(FILE)
    files = saved.get("files") if isinstance(saved, dict) and saved.get("format") == FORMAT else None
    files = files if isinstance(files, dict) else {}
    out: dict[str, dict[int, Talk]] = {}
    changed = False
    for path, sid, cli in tokens._files(begin):
        if cli == "claude" and path.stem != sid:
            continue  # a subagent's: it speaks to its session alone
        try:
            size = path.stat().st_size
        except OSError:
            continue
        entry = files.get(str(path))
        if not _sound(entry) or entry.get("size", entry["at"]) > size:
            entry = {"from": first.toordinal(), "at": -1, "days": {}, "last": []}
        earlier = entry["from"] > first.toordinal()
        if (new := entry.get("size", entry["at"]) != size) or earlier:  # size: the file's as it was read, packed or not
            try:
                if new:
                    READERS[cli](path, entry, begin)
                if earlier:  # the days before those it was read for
                    before = {"from": first.toordinal(), "at": -1, "days": {}, "last": []}
                    READERS[cli](path, before, begin, entry["from"])
                    entry = entry | {"from": before["from"], "days": _both(before["days"], entry["days"])}
            except (OSError, ValueError):
                continue
            files[str(path)], changed = entry | {"size": size}, True
        for day, row in entry["days"].items():
            if int(day) >= first.toordinal():
                out.setdefault(sid, {}).setdefault(int(day), Talk()).add(_talk(row))
    if changed:
        try:
            write_json(FILE, {"format": FORMAT, "files": {at: e for at, e in files.items() if Path(at).exists()}}, indent=None)
        except OSError:
            pass  # only slower the next time
    return out


def _both(a: dict, b: dict) -> dict:
    return a | {day: row if day not in a else whole((_talk(a[day]), _talk(row))).row() for day, row in b.items()}


def _sound(entry: object) -> bool:
    return (isinstance(entry, dict) and all(isinstance(entry.get(name), int) for name in ("at", "from"))
            and isinstance(entry.get("days"), dict) and all(day.isdecimal() for day in entry["days"])
            and isinstance(entry.get("last"), list))


class _Days:
    """An entry's days, added to while a file is read."""

    def __init__(self, entry: dict, until: int = 0) -> None:
        self.entry, self.until = entry, until  # until: the day the entry has already, 0: none
        self.days = {int(day): _talk(row) for day, row in entry["days"].items()}
        self.over = False  # come to the day the entry has already
        self.slots: dict[int, int] = {}  # a quarter of an hour since the epoch -> its day by the clock

    def at(self, stamp: object) -> Talk | None:
        """The day of a record; None: before the days asked for, or it has no time."""
        moment = tokens._moment(stamp)
        if moment is None:
            return None
        slot = moment // 900
        if slot not in self.slots:
            self.slots[slot] = date.fromtimestamp(moment).toordinal()
        day = self.slots[slot]
        self.over = self.over or 0 < self.until <= day
        return self.days.setdefault(day, Talk()) if day >= self.entry["from"] and not self.over else None

    def said(self, stamp: object, text: str) -> None:
        """You said it."""
        if text and not STARTED.match(text.lstrip()) and (day := self.at(stamp)) is not None:
            day.yours += 1
            day.your_words += len(text.split())

    def answered(self, stamp: object, text: str) -> None:
        """They did."""
        if text and (day := self.at(stamp)) is not None:
            day.their_words += len(text.split())

    def done(self, offset: int) -> None:
        self.entry["days"] = {str(day): talk.row() for day, talk in self.days.items()}
        self.entry["at"] = offset


# --- Claude Code ------------------------------------------------------------------------------------------

def _claude(path: Path, entry: dict, begin: float, until: int = 0) -> None:
    days, taken = _Days(entry, until), list(entry["last"])
    known = set(taken)
    with path.open("rb", buffering=1 << 20) as f:  # lines of megabytes: with the usual 8 KB it takes half as long again
        offset = entry["at"] if entry["at"] >= 0 else _where(f, begin)
        f.seek(offset)
        for line in whole_lines(f):
            if days.over:
                break
            offset += len(line)
            # Most of a transcript is what tools gave back, and what was sent to the API: only what can matter is parsed.
            if line.startswith(b'{"type":"api-'):
                continue
            if b'"type":"assistant"' in line:
                if b'"type":"text"' not in line:
                    continue
            elif b'"answers":' in line or b'"kind":"peer"' in line or b'"queued_command"' in line:
                pass
            elif b'"type":"user"' not in line or b'"tool_use_id"' in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and not record.get("isSidechain"):
                _claude_record(record, days, known, taken)
    entry["last"] = taken[-200:]  # a message can be written down twice, a little apart
    days.done(offset)


def _claude_record(record: dict, days: _Days, known: set[str], taken: list[str]) -> None:
    kind, at = record.get("type"), record.get("timestamp")
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    if kind == "assistant":
        content = message.get("content")
        days.answered(at, " ".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
                      if isinstance(content, list) else "")
        return
    attached = record.get("attachment") if isinstance(record.get("attachment"), dict) else {}
    held = attached if attached.get("type") == "queued_command" else record
    origin = held.get("origin") if isinstance(held.get("origin"), dict) else {}
    if origin.get("kind") == "peer":
        if origin.get("senderTaskId") or origin.get("msg_id") in known:  # its own subagent's report; told already
            return
        if origin.get("msg_id"):
            known.add(str(origin["msg_id"]))
            taken.append(str(origin["msg_id"]))
        if (day := days.at(at)) is not None:
            day.heard[str(origin.get("name") or "").lower()] += 1
        return
    result = record.get("toolUseResult")
    if isinstance(result, dict) and isinstance(result.get("answers"), dict) and isinstance(result.get("questions"), list):
        if (day := days.at(at)) is not None:
            day.questions += len(result["answers"])
    elif said := typed_mid_turn(record):
        days.said(at, said)
    elif origin.get("kind") in (None, "human") and _is_real_prompt(record):
        content = message.get("content")
        days.said(at, content if isinstance(content, str) else " ".join(
            str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text"))


def _where(f: BinaryIO, begin: float) -> int:
    """Where in a transcript the records from `begin` on start: it is written in order, so by halving."""
    f.seek(0, 2)
    low, high = 0, f.tell()  # what is before low is older; what is from high on is not, or the end
    while high - low > 1 << 20:
        middle = (low + high) // 2
        f.seek(middle)
        f.readline()
        moment = None
        while f.tell() < high and moment is None:
            line = f.readline()
            if not line:
                break
            found = STAMP.search(line)
            moment = tokens._moment(found[1].decode("ascii", "replace")) if found else None
        if moment is None or moment >= begin:
            high = middle
        else:
            low = middle
    if low == 0:
        return 0
    f.seek(low)
    f.readline()
    return f.tell()


# --- the others ---------------------------------------------------------------------------------------------

def _codex(path: Path, entry: dict, _begin: float, until: int = 0) -> None:
    from . import codex

    days = _Days(entry, until)
    f, _ = codex._opened(path)
    with f:
        offset = max(0, entry["at"])
        f.seek(offset)
        for line in f:
            if not line.endswith(b"\n"):
                break
            offset += len(line)
            if b"_message" not in line and b"item_completed" not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            said = codex._message(record) if isinstance(record, dict) else None
            if said is not None:
                (days.said if said[0] == "user" else days.answered)(record.get("timestamp"), said[1])
    days.done(offset)


def _agy(path: Path, entry: dict, _begin: float, until: int = 0) -> None:
    from .agy import _clean_user_text

    days = _Days(entry, until)
    with path.open("rb") as f:
        offset = max(0, entry["at"])
        f.seek(offset)
        for line in whole_lines(f):
            offset += len(line)
            you = b'"USER_EXPLICIT"' in line
            if not you and b'"PLANNER_RESPONSE"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            if record.get("type") == "USER_INPUT" and you:
                days.said(record.get("created_at"), _clean_user_text(str(record.get("content") or "")))
            elif record.get("type") == "PLANNER_RESPONSE":
                days.answered(record.get("created_at"), str(record.get("content") or ""))
    days.done(offset)


READERS: dict[str, Callable[..., None]] = {"claude": _claude, "codex": _codex, "agy": _agy}


def whole(said: Iterable[Talk]) -> Talk:
    out = Talk()
    for one in said:
        out.add(one)
    return out
