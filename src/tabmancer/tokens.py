"""Token use, tools and working time per session and day, from the session files.

Every Claude Code reply in a transcript carries the API's usage counts. A reply split
over several records repeats the same counts under the same message id, and a forked
session starts with a copy of its parent's history, so counts are kept per message and
each message is counted once, for the session that was created first. Each reply also
names the tools it called and the files it edited, and its time stamp says when the
work happened.

Codex, when it is on, adds its rollouts: running token totals, tool calls and patches.

Session files only grow. The cache remembers how far each one has been read, so after
the first run only what was appended since is read.
"""

from __future__ import annotations

import atexit
import json
import math
import os
import re
import threading
import time as clock
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import cached_property
from operator import attrgetter
from pathlib import Path

from .config import config_dir, read_json, write_text
from .sessions import EDIT_TOOLS, _glob, claude_dirs

CACHE_FILE = "tokens.json"
CACHE_FORMAT = 2  # bump when the row layout changes
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
IDLE_SECONDS = 5 * 60  # a longer gap between two replies is a break, not work
ALONE_SECONDS = 60     # what a reply after a break counts for
PATCHED = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$", re.MULTILINE)
_lock = threading.Lock()  # one scan at a time: they share the cache file
KEEP_BACK_DAYS = 45  # counted once per run, so the history has the days the 30-day cleanup takes next
SAVE_EVERY = 300  # seconds: the cache is kept in memory between counts and written this seldom
# The cache as the last count left it, with the file's size and time when it was read or written: a
# count reads tokens.json again only when something else wrote it. Reading and writing its many
# megabytes every minute held up the dashboard's screen for a second each time.
_memory: dict = {"stamp": None, "entries": None, "saved": 0.0}


@dataclass
class Tokens:
    input: int = 0        # sent fresh, without the cache
    cache_write: int = 0  # written to the cache
    cache_read: int = 0   # read back from the cache: the conversation so far, every turn
    output: int = 0       # what the model wrote, thinking included
    unsplit: int = 0      # of the four, which ones not known: days from Claude Code's own record (history)

    @property
    def total(self) -> int:
        return self.input + self.cache_write + self.cache_read + self.output + self.unsplit

    def add(self, other: Tokens) -> None:
        self.input += other.input
        self.cache_write += other.cache_write
        self.cache_read += other.cache_read
        self.output += other.output
        self.unsplit += other.unsplit


def human(count: float) -> str:
    """1234 -> 1.2k, 5_300_000 -> 5.3M, 8_264_000_000 -> 8.3B."""
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if count >= size * 0.9995:  # 999 960 is 1M, not 1000k
            value = count / size
            return f"{value:.0f}{unit}" if value >= 100 else f"{value:.1f}{unit}".replace(".0", "")
    return f"{count:.0f}"


def cut(amounts: list[int], most: int) -> list[int]:
    """The amounts, each less by its share where they come to more than `most` together; else as they are."""
    have = sum(amounts)
    if have <= most:
        return amounts
    out = [n * max(0, most) // have for n in amounts]
    short = max(0, most) - sum(out)  # what the rounding took: to the largest
    for i in sorted(range(len(out)), key=lambda i: -amounts[i])[:short]:
        out[i] += 1
    return out


def scaled(count: float) -> tuple[float, str, int]:
    """A count as (number, unit word, decimals) for a big-digit display: 2.1 billion, 612 million."""
    for size, word in ((1e9, "billion"), (1e6, "million"), (1e3, "thousand")):
        if count >= size:
            decimals = 1 if count / size < 10 else 0
            return round(count / size, decimals), word, decimals
    return count, "tokens", 0


def duration(seconds: float) -> str:
    """3h 20m, 45m, 0m."""
    minutes = int(seconds // 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


@dataclass
class Event:
    """One reply (or, for Codex, one usage update or tool call)."""
    session: str
    at: int  # epoch seconds
    model: str
    use: Tokens
    tools: list[str]
    files: list[str]


@dataclass
class Activity:
    """When the work happened. Wall time merges sessions that ran side by side."""
    day_seconds: list[float]                 # wall time per day of the window, oldest first
    slot_seconds: list[list[float]]          # [weekday 0=Monday][hour], wall time
    session_seconds: dict[str, float]        # per session, inside the window
    sessions_per_day: list[int]              # sessions with any activity that day
    day_hours: list[list[float]] = field(default_factory=list)  # [day of the window][hour], wall time


@dataclass
class Day:
    """A day of work as the history keeps it (history.py), once its sessions' files may be gone:
    the tokens, by model and by project folder, the time at work and in which hours, the sessions
    and the tool calls. A day from Claude Code's own record has the tokens by model only, and
    those unsplit."""
    use: Tokens = field(default_factory=Tokens)
    models: dict[str, Tokens] = field(default_factory=dict)
    projects: dict[str, tuple[Tokens, int, float]] = field(default_factory=dict)  # folder -> use, sessions, seconds
    seconds: float = 0.0
    hours: list[float] = field(default_factory=lambda: [0.0] * 24)
    sessions: int = 0
    tools: dict[str, int] = field(default_factory=dict)
    calls: int = 0  # tool calls, where only their number is known
    source: str = "tabmancer"  # or "claude": from ~/.claude/stats-cache.json
    teams: dict | None = None  # whose work it was and in which hours (teamstats.kept); None: not kept
    said: dict | None = None  # who said how much and how many worked at once (wraptell.of_day); None: not kept
    # In a count's archive: this is what the files no longer tell of a day they still tell some of. `teams` is the
    # whole day's all the same (teamstats.period takes off what the files tell: that needs the sessions' names).
    part: bool = False


@dataclass
class Report:
    """What happened in the window that ends today, plus each session's tokens over its whole life."""

    first: date
    days: int
    cells: dict[tuple[str, int], Tokens] = field(default_factory=dict)  # (session, day ordinal)
    models: dict[str, Tokens] = field(default_factory=dict)  # inside the window
    folders: dict[str, str] = field(default_factory=dict)  # session id -> the folder it was last in
    clis: dict[str, str] = field(default_factory=dict)  # session id -> claude or codex
    events: list[Event] = field(default_factory=list)  # every event, oldest first, whole life
    # What the history tells of the window's days (history.attach): a day whose sessions' files are gone, or of one
    # they still tell some of (Day.part) only what is missing. So cells and events and this add up, nothing twice.
    archive: dict[int, Day] = field(default_factory=dict)  # day ordinal -> Day
    whole: bool = False  # from the first day anything was kept: all time (history.collect(None))

    @property
    def start(self) -> float:
        return datetime.combine(self.first, time.min).timestamp()

    @property
    def last(self) -> date:
        """The window's last day: the day the report was collected, which is not today any more once
        midnight has passed and the report is still the one from before it."""
        return self.first + timedelta(days=self.days - 1)

    def in_window(self, day: int) -> bool:
        return day >= self.first.toordinal()

    def total(self, sessions: set[str] | None = None, last_days: int | None = None) -> Tokens:
        """Use inside the window, or only over today and the last_days - 1 before it."""
        start = self.first.toordinal() if last_days is None else self.last.toordinal() - last_days + 1
        out = Tokens()
        for (sid, day), use in self.cells.items():
            if day >= start and (sessions is None or sid in sessions):
                out.add(use)
        if sessions is None:
            for day, kept in self.archive.items():
                if day >= start:
                    out.add(kept.use)
        return out

    def between(self, first: date, last: date) -> Tokens:
        out = Tokens()
        for (_, day), use in self.cells.items():
            if first.toordinal() <= day <= last.toordinal():
                out.add(use)
        for day, kept in self.archive.items():
            if first.toordinal() <= day <= last.toordinal():
                out.add(kept.use)
        return out

    def daily(self, sessions: set[str] | None = None) -> list[Tokens]:
        """One entry per day of the window, oldest first."""
        out = [Tokens() for _ in range(self.days)]
        start = self.first.toordinal()
        for (sid, day), use in self.cells.items():
            if 0 <= day - start < self.days and (sessions is None or sid in sessions):
                out[day - start].add(use)
        if sessions is None:
            for day, kept in self.archive.items():
                if 0 <= day - start < self.days:
                    out[day - start].add(kept.use)
        return out

    def hourly(self) -> list[int]:
        """Today's tokens per hour, from midnight up to the hour now."""
        midnight = datetime.combine(date.today(), time.min).timestamp()
        out = [0] * (datetime.now().hour + 1)
        for event in reversed(self.events):  # oldest first: today's are at the end
            if event.at < midnight:
                break
            hour = datetime.fromtimestamp(event.at).hour
            if hour < len(out):
                out[hour] += event.use.total
        return out

    def per_session(self, whole_life: bool = False) -> dict[str, Tokens]:
        out: dict[str, Tokens] = {}
        for (sid, day), use in self.cells.items():
            if whole_life or self.in_window(day):
                out.setdefault(sid, Tokens()).add(use)
        return out

    def session(self, session_id: str) -> Tokens:
        """Everything one session has used, including days before the window."""
        out = Tokens()
        for (sid, _), use in self.cells.items():
            if sid == session_id:
                out.add(use)
        return out

    def window_events(self) -> list[Event]:
        start = self.start
        return [e for e in self.events if e.at >= start]

    def tools(self) -> Counter[str]:
        out = Counter(name for e in self.window_events() for name in e.tools)
        for kept in self.archive.values():
            out.update(kept.tools)
        return out

    def calls(self) -> int:
        """Tool calls in the window, the history's days whose tools are not named among them."""
        return sum(self.tools().values()) + sum(kept.calls for kept in self.archive.values())

    def edited(self) -> Counter[tuple[str, str]]:
        """(session, file path) -> edits, inside the window."""
        return Counter((e.session, path) for e in self.window_events() for path in e.files)

    def wall_seconds(self, sessions: set[str]) -> float:
        """Time at work in the window for these sessions together, side by side ones counted once."""
        return self.wall_seconds_by({"": sessions})[""]

    def wall_seconds_by(self, groups: dict[str, set[str]]) -> dict[str, float]:
        """wall_seconds for each group of sessions (a project's), the events gone through once."""
        spans = self._stretches
        return {key: _merged([span for sid in ids for span in spans.get(sid, ())], self.start, float("inf"))
                for key, ids in groups.items()}

    @cached_property
    def _stamps(self) -> dict[str, list[int]]:
        """session -> when it replied in the window. Kept, as by_day and what is made of them: the pages of the stats
        ask for them a dozen times each. A report's events do not change once it is counted."""
        start = self.start
        out: dict[str, list[int]] = {}
        for event in self.events:
            if event.at >= start:
                out.setdefault(event.session, []).append(event.at)
        for times in out.values():
            times.sort()
        return out

    @cached_property
    def _stretches(self) -> dict[str, list[tuple[float, float]]]:
        return {sid: _spans({sid: times}) for sid, times in self._stamps.items()}

    def session_seconds(self, sid: str) -> float:
        """A session's time at work in the window."""
        return sum(stop - start for start, stop in self._stretches.get(sid, ()))

    @cached_property
    def activity(self) -> Activity:
        """What the files tell and what the history adds to it."""
        told = self._told
        out = Activity(list(told.day_seconds), [list(row) for row in told.slot_seconds], told.session_seconds,
                       list(told.sessions_per_day), [list(row) for row in told.day_hours])
        for day, kept in self.archive.items():
            index = day - self.first.toordinal()
            if 0 <= index < self.days:
                out.day_seconds[index] += kept.seconds
                out.sessions_per_day[index] += kept.sessions
                weekday = date.fromordinal(day).weekday()
                for hour, seconds in enumerate(kept.hours[:24]):
                    out.day_hours[index][hour] += seconds
                    out.slot_seconds[weekday][hour] += seconds
        return out

    @cached_property
    def _told(self) -> Activity:
        """The activity of the sessions whose files are there."""
        start = self.start
        day0 = self.first.toordinal()
        stamps = self._stamps
        spans: list[tuple[float, float]] = []
        per_session: dict[str, float] = {}
        active_days: list[set[str]] = [set() for _ in range(self.days)]
        for sid, times in stamps.items():
            previous = None
            for moment in times:
                gap = moment - previous if previous is not None else None
                credit = gap if gap is not None and gap <= IDLE_SECONDS else ALONE_SECONDS
                spans.append((moment - credit, moment))
                per_session[sid] = per_session.get(sid, 0.0) + credit
                index = date.fromtimestamp(moment).toordinal() - day0
                if 0 <= index < self.days:
                    active_days[index].add(sid)
                previous = moment
        day_seconds = [0.0] * self.days
        day_hours = [[0.0] * 24 for _ in range(self.days)]
        slots = [[0.0] * 24 for _ in range(7)]
        spans.sort()
        merged: list[list[float]] = []
        for begin, end in spans:  # side by side sessions count once on the clock
            if merged and begin <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([begin, end])
        for begin, end in merged:
            moment = max(begin, start)
            while moment < end:  # split at hour boundaries
                local = datetime.fromtimestamp(moment)
                hour_end = (local.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).timestamp()
                piece = min(end, hour_end) - moment
                index = local.date().toordinal() - day0
                if 0 <= index < self.days:
                    day_seconds[index] += piece
                    day_hours[index][local.hour] += piece
                slots[local.weekday()][local.hour] += piece
                moment += piece
        return Activity(day_seconds, slots, per_session, [len(s) for s in active_days], day_hours)

    def week_against_last(self) -> tuple[dict, dict] | None:
        """This week (today and the six days before) against the seven before; None if the
        window is too short to hold both."""
        if self.days < 14:
            return None
        today = self.last  # past midnight, date.today() ran the index out of the window (IndexError)
        weeks = []
        for back in (0, 7):
            last = today - timedelta(days=back)
            first = last - timedelta(days=6)
            use = self.between(first, last)
            index = [(first - self.first).days + i for i in range(7)]
            weeks.append({"tokens": use.total, "output": use.output,
                          "seconds": sum(self.activity.day_seconds[i] for i in index),
                          "sessions": len({e.session for e in self.window_events()
                                           if first <= date.fromtimestamp(e.at) <= last})
                          + sum(kept.sessions for day, kept in self.archive.items()
                                if first.toordinal() <= day <= last.toordinal())})
        return weeks[0], weeks[1]


    @cached_property
    def by_day(self) -> dict[int, list[Event]]:
        """The window's replies by day."""
        out: dict[int, list[Event]] = {}
        starts: dict[int, int] = {}  # a quarter of an hour since the epoch -> its day by the clock
        for event in self.window_events():
            slot = event.at // 900
            if slot not in starts:
                starts[slot] = date.fromtimestamp(event.at).toordinal()
            out.setdefault(starts[slot], []).append(event)
        return out

    def day(self, ordinal: int) -> Day:
        """One day of the window as the history keeps it: from the sessions' replies that day."""
        begin = datetime.combine(date.fromordinal(ordinal), time.min).timestamp()
        end = begin + 86400
        index = ordinal - self.first.toordinal()
        out = Day(seconds=self.activity.day_seconds[index], hours=list(self.activity.day_hours[index]),
                  sessions=self.activity.sessions_per_day[index])
        by_session: dict[str, Tokens] = {}
        stamps: dict[str, list[int]] = {}
        tools: Counter[str] = Counter()
        for event in self.by_day.get(ordinal, ()):
            stamps.setdefault(event.session, []).append(event.at)
            tools.update(event.tools)
            if event.use.total:
                out.models.setdefault(event.model, Tokens()).add(event.use)
        for (sid, day), use in self.cells.items():
            if day == ordinal:
                by_session[sid] = use
                out.use.add(use)
        folders: dict[str, list[str]] = {}
        for sid in set(by_session) | set(stamps):
            folders.setdefault(self.folders.get(sid, ""), []).append(sid)
        for folder, ids in folders.items():
            use = Tokens()
            for sid in ids:
                use.add(by_session.get(sid, Tokens()))
            seconds = _wall({sid: stamps[sid] for sid in ids if sid in stamps}, begin, end)
            out.projects[folder] = (use, len(ids), seconds)
        out.tools = dict(tools)
        return out


def _wall(stamps: dict[str, list[int]], begin: float, end: float) -> float:
    """Time at work between begin and end for these sessions together, side by side counted once."""
    return _merged(_spans(stamps), begin, end)


def _merged(spans: list[tuple[float, float]], begin: float, end: float) -> float:
    total, reach = 0.0, begin
    for start, stop in sorted(spans):
        stop = min(stop, end)
        if stop > reach:
            total += stop - max(start, reach)
            reach = stop
    return total


def _spans(stamps: dict[str, list[int]]) -> list[tuple[float, float]]:
    """The stretch of work each reply stands for: back to the previous reply of its session
    if that was within IDLE_SECONDS, else ALONE_SECONDS."""
    spans = []
    for times in stamps.values():
        previous = None
        for moment in sorted(times):
            gap = moment - previous if previous is not None else None
            spans.append((moment - (gap if gap is not None and gap <= IDLE_SECONDS else ALONE_SECONDS), moment))
            previous = moment
    return spans


def _count(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _moment(stamp) -> int | None:
    if not isinstance(stamp, str):
        return None
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    try:
        return int(moment.timestamp())
    except (OverflowError, OSError, ValueError):
        return None


def _scan(path: Path, entry: dict) -> None:
    """Add the rows written to a Claude Code transcript since entry["offset"].

    A row is [message id, epoch seconds, model, input, cache write, cache read, output,
    tools called, files edited]. A line without its newline is still being written;
    it is read next time.
    """
    rows: list[list] = entry["rows"]
    index = {row[0]: row for row in rows}
    offset = entry["offset"]
    with path.open("rb") as f:
        f.seek(offset)
        for line in f:
            if not line.endswith(b"\n"):
                break
            offset += len(line)
            if b'"usage"' not in line or b'"assistant"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict) or record.get("type") != "assistant":
                continue
            message = record.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
            if not isinstance(usage, dict):
                continue
            counts = [_count(usage.get(name)) for name in FIELDS]
            at = _moment(record.get("timestamp"))
            if not any(counts) or at is None:
                continue  # an error placeholder, or a record with no date to put it on
            if isinstance(record.get("cwd"), str):
                entry["cwd"] = record["cwd"]  # the latest, as in the session list
            tools, files = _tool_calls(message.get("content"))
            key = str(message.get("id") or record.get("requestId") or f"{path}:{offset}")
            row = index.get(key)
            if row is None:
                row = index[key] = [key, at, str(message.get("model") or "?"), *counts, tools, files]
                rows.append(row)
            else:  # the same reply again, with its next content block
                row[3:7] = [max(a, b) for a, b in zip(row[3:7], counts)]
                row[7] += tools
                row[8] += files
    entry["offset"] = offset


def _tool_calls(content) -> tuple[list[str], list[str]]:
    tools, files = [], []
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        name = str(block.get("name") or "?")
        tools.append(name)
        if name in EDIT_TOOLS:
            given = block.get("input") if isinstance(block.get("input"), dict) else {}
            target = given.get("file_path") or given.get("notebook_path")
            if isinstance(target, str):
                files.append(target)
    return tools, files


def _scan_codex(path: Path, entry: dict) -> None:
    """The same for a Codex rollout (.jsonl or compressed .jsonl.zst): a row per usage update
    (from the running totals) and per tool call."""
    from . import codex

    rows: list[list] = entry["rows"]
    state = entry.setdefault("codex", {"total": [0, 0, 0], "model": "?"})
    offset = entry["offset"]
    f, size = codex._opened(path)
    with f:
        if offset > size:
            offset = 0
        f.seek(offset)
        for line in f:
            if not line.endswith(b"\n"):
                break
            offset += len(line)
            if not any(word in line for word in (b'"token_count"', b'"turn_context"', b'"session_meta"',
                                                  b'_call"')):
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            payload = record.get("payload") if isinstance(record, dict) else None
            if not isinstance(payload, dict):
                continue
            kind = record.get("type")
            if kind == "session_meta":
                entry["session"] = str(payload.get("id") or entry["session"])
                entry["cwd"] = str(payload.get("cwd") or "").removeprefix("\\\\?\\")
                continue
            if kind == "turn_context":
                state["model"] = str(payload.get("model") or state["model"])
                continue
            at = _moment(record.get("timestamp"))
            if at is None:
                continue
            key = f"codex:{entry['session']}:{offset}"
            if kind == "event_msg" and payload.get("type") == "token_count":
                info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
                total = info.get("total_token_usage") if isinstance(info.get("total_token_usage"), dict) else {}
                now = [_count(total.get("input_tokens")), _count(total.get("cached_input_tokens")),
                       _count(total.get("output_tokens"))]
                before = state["total"]
                # A total that went down started over (a resumed session): count it whole.
                delta = now if any(a < b for a, b in zip(now, before)) else [a - b for a, b in zip(now, before)]
                state["total"] = now
                if any(delta):
                    fresh, cached, out = delta
                    rows.append([key, at, state["model"], max(0, fresh - cached), 0, cached, out, [], []])
            elif kind == "response_item" and payload.get("type") in ("function_call", "custom_tool_call"):
                name = str(payload.get("name") or "?")
                text = payload.get("input") or payload.get("arguments") or ""
                files = PATCHED.findall(text) if name == "apply_patch" and isinstance(text, str) else []
                rows.append([key, at, state["model"], 0, 0, 0, 0, [name], files])
    entry["offset"] = offset


def _scan_agy(path: Path, entry: dict) -> None:
    """Scan an Antigravity CLI transcript.jsonl for per-step token counts, tools and edited files."""
    from .agy import EDIT_TOOLS as AGY_EDIT_TOOLS
    from .agy import _parse_arg_string

    rows: list[list] = entry["rows"]
    offset = entry["offset"]
    with path.open("rb") as f:
        f.seek(offset)
        for line in f:
            if not line.endswith(b"\n"):
                break
            offset += len(line)
            if b'"PLANNER_RESPONSE"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict) or record.get("type") != "PLANNER_RESPONSE":
                continue
            at = _moment(record.get("created_at"))
            if at is None:
                continue
            model = str(record.get("model") or "?")
            inp = _count(record.get("input_tokens"))
            cached = _count(record.get("cache_read_tokens"))
            out = _count(record.get("output_tokens"))
            tools: list[str] = []
            files: list[str] = []
            calls = record.get("tool_calls") if isinstance(record.get("tool_calls"), list) else []
            for call in calls:
                if not isinstance(call, dict):
                    continue
                name = str(call.get("name") or "")
                if name:
                    tools.append(name)
                if name in AGY_EDIT_TOOLS:
                    args = call.get("args") if isinstance(call.get("args"), dict) else {}
                    target = _parse_arg_string(args.get("Path") or args.get("TargetFile") or args.get("path"))
                    if target and target not in files:
                        files.append(target)
            if inp or cached or out or tools:
                key = f"agy:{entry['session']}:{record.get('step_index', offset)}"
                rows.append([key, at, model, inp, 0, cached, out, tools, files])
    entry["offset"] = offset


def _files(cutoff: float) -> list[tuple[Path, str, str]]:
    """Session files written since cutoff: (path, session id, cli)."""
    from . import clis, teams

    on = clis.enabled()
    found: list[tuple[Path, str, str]] = []
    if "claude" in on:
        seen_real: set[str] = set()
        for folder, _profile in claude_dirs():
            projects = folder / "projects"
            for p, sid in ([(p, p.stem) for p in _glob(projects, "*/*.jsonl")]
                           + [(p, p.parent.parent.name) for p in _glob(projects, "*/*/subagents/*.jsonl")]):
                try:
                    real = os.path.normcase(str(p.resolve()))
                except OSError:
                    continue
                if real in seen_real:
                    continue
                seen_real.add(real)
                found.append((p, sid, "claude"))
    if "codex" in on or teams.has_cli("codex"):
        from . import codex

        codex_paths = (_glob(codex.home() / "sessions", "*/*/*/rollout-*.jsonl")
                       + _glob(codex.home() / "sessions", f"*/*/*/rollout-*.jsonl{codex.ZST}"))
        found += [(p, codex.rollout_id(p), "codex") for p in codex_paths]
    if "agy" in on or teams.has_cli("agy"):
        from . import agy

        found += [(p, p.parents[2].name, "agy")
                  for p in _glob(agy.home() / "brain", "*/.system_generated/logs/transcript.jsonl")]
    out = []
    for path, sid, cli in found:
        try:
            if path.stat().st_mtime >= cutoff:
                out.append((path, sid, cli))
        except OSError:
            continue
    return out


def _stamp() -> tuple:
    """Which tokens.json, and as it is now: its size and time, or none."""
    path = config_dir() / CACHE_FILE
    try:
        found = path.stat()
    except OSError:
        return str(path), None
    return str(path), found.st_size, found.st_mtime_ns


def _load_entries() -> dict:
    """The cache's entries: from memory while tokens.json is as the last count left it."""
    stamp = _stamp()
    if _memory["entries"] is not None and stamp == _memory["stamp"]:
        return _memory["entries"]
    cached = read_json(CACHE_FILE)
    entries = cached.get("entries", {}) if isinstance(cached, dict) and cached.get("format") == CACHE_FORMAT else {}
    _memory.update(stamp=stamp, entries=entries, saved=clock.monotonic())
    return entries


def _keep_entries(entries: dict, changed: bool) -> None:
    """Kept in memory; written to tokens.json when it changed and was last written SAVE_EVERY
    seconds ago (or never), and by save()."""
    _memory["entries"] = entries
    _memory["dirty"] = _memory.get("dirty", False) or changed
    unsaved = _memory["stamp"] is None or _memory["stamp"][1] is None  # no file yet: written at once
    if _memory["dirty"] and (unsaved or clock.monotonic() - _memory["saved"] >= SAVE_EVERY):
        _save_locked()


def _as_json(entries: dict) -> str:
    """tokens.json's text, an entry at a time: made in one call, its many megabytes held up every other thread
    till done (the window for some 85 ms, measured), as json.dumps lets none in."""
    each = (f"{json.dumps(key, ensure_ascii=False)}: {json.dumps(entry, ensure_ascii=False)}"
            for key, entry in entries.items())
    return f'{{"format": {json.dumps(CACHE_FORMAT)}, "entries": {{{", ".join(each)}}}}}'


def _save_locked() -> None:
    try:
        write_text(CACHE_FILE, _as_json(_memory["entries"]))
    except OSError:
        return  # a read-only config folder only costs speed
    _memory.update(stamp=_stamp(), saved=clock.monotonic(), dirty=False)


def save() -> None:
    """What the counts read since tokens.json was last written, written now (the dashboard closing)."""
    with _lock:
        # Only where they were counted: a test's few files, saved after its folder was gone, took the place of the real ones.
        here = _memory["stamp"] is not None and _memory["stamp"][0] == str(config_dir() / CACHE_FILE)
        if here and _memory.get("dirty") and _memory["entries"] is not None:
            _save_locked()


atexit.register(save)  # the dashboard closing, or a command done: nothing counted is lost


def collect(days: float = 14) -> Report:
    """What happened over today and the days before it, `days` days in all."""
    with _lock:
        return _collect(days)


def _born(path: Path, stat) -> float:
    """When a transcript was begun: the file's birth time where the system keeps one (Windows, macOS),
    else the time of its first record. Linux has no birth time, and the change time it fell back to
    moves with every write: a parent that went on after its fork looked born after it, and the
    fork was given the parent's replies."""
    born = getattr(stat, "st_birthtime", None)
    if born:
        return born
    try:
        with path.open("rb") as f:
            for raw in f.read(64 * 1024).split(b"\n")[:50]:
                try:
                    stamp = json.loads(raw).get("timestamp")
                except (ValueError, AttributeError):
                    continue
                if isinstance(stamp, str):
                    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except (OSError, ValueError):
        pass
    return stat.st_mtime


def _agy_family(entries: dict[str, dict]) -> dict[str, tuple[str, str]]:
    """agy's conversation index read for the sessions counted: each one's top conversation and folder
    (agy.lineage). Only read when an agy session is in the window."""
    if not any(entry.get("cli") == "agy" for entry in entries.values()):
        return {}
    from . import agy

    try:
        return agy.lineage()
    except (OSError, ValueError):
        return {}


@dataclass
class _Part:
    """What one transcript adds to a report, kept from one count to the next: made anew only when it grew, or when
    what other transcripts told before it did."""

    size: int
    mtime: int
    session: str
    ids: frozenset[str]  # the replies in it
    without: frozenset[str]  # those another transcript told already (a fork's copies): not in the rest
    events: list[Event]  # oldest first
    cells: dict[int, Tokens]  # the days
    models: dict[tuple[int, str], Tokens]  # each day's, by model


_parts: dict[str, _Part] = {}  # of the last count, by transcript


def _part(entry: dict, sid: str, known: _Part | None, seen: set[str]) -> _Part:
    same = known is not None and (known.size, known.mtime, known.session) == (entry["size"], entry["mtime"], sid)
    ids = known.ids if known is not None and same else frozenset(row[0] for row in entry["rows"])
    without = ids & seen
    if known is not None and same and known.without == without:
        return known
    part = _Part(entry["size"], entry["mtime"], sid, ids, without, [], {}, {})
    here = set(without)
    for message_id, at, model, *rest in entry["rows"]:
        if message_id in here:
            continue
        here.add(message_id)
        use = Tokens(*rest[:4])
        if use.total:
            day = date.fromtimestamp(at).toordinal()
            part.cells.setdefault(day, Tokens()).add(use)
            part.models.setdefault((day, model), Tokens()).add(use)
        part.events.append(Event(sid, at, model, use, rest[4], rest[5]))
    part.events.sort(key=attrgetter("at"))
    return part


def _collect(days: float) -> Report:
    global _parts
    span = max(1, math.ceil(days))
    first = date.today() - timedelta(days=span - 1)
    cutoff = datetime.combine(first, time.min).timestamp()
    entries = _load_entries()
    fresh: dict[str, dict] = {}
    changed = not entries
    for path, sid, cli in _files(cutoff):
        try:
            stat = path.stat()
        except OSError:
            continue
        key = str(path)
        entry = entries.get(key)
        if entry and entry.get("size") == stat.st_size and entry.get("mtime") == stat.st_mtime_ns:
            fresh[key] = entry
            continue
        if not entry or entry.get("offset", 0) > stat.st_size:  # new, or rewritten shorter
            entry = {"session": sid, "cli": cli, "main": cli in ("codex", "agy") or path.stem == sid,
                     "rows": [], "offset": 0, "cwd": "",
                     # Created first wins a reply that a fork copied.
                     "born": _born(path, stat)}
        try:
            scanner = _scan_codex if cli == "codex" else _scan_agy if cli == "agy" else _scan
            scanner(path, entry)
        except OSError:
            continue
        entry.update(size=stat.st_size, mtime=stat.st_mtime_ns)
        fresh[key] = entry
        changed = True
    # Keep what a wider --days run read, as long as the file is still there.
    kept = {key: entry for key, entry in entries.items() if key not in fresh and os.path.exists(key)}
    changed = changed or len(kept) + len(fresh) != len(entries)
    _keep_entries(fresh | kept, changed)

    report = Report(first=first, days=span)
    seen: set[str] = set()
    family = _agy_family(fresh)
    parts: dict[str, _Part] = {}
    for key, entry in sorted(fresh.items(), key=lambda item: (item[1].get("born", 0), item[0])):
        sid = entry["session"]
        folder = entry.get("cwd") or ""
        if entry.get("cli") == "agy" and sid in family:
            sid, folder = family[sid][0], family[sid][1] or folder  # a nested conversation is its parent's
        report.clis[sid] = entry.get("cli", "claude")
        if folder and (entry.get("main") or sid not in report.folders):
            report.folders[sid] = folder  # a subagent's folder only stands in for a missing one
        part = parts[key] = _part(entry, sid, _parts.get(key), seen)
        seen |= part.ids
        for day, use in part.cells.items():
            report.cells.setdefault((sid, day), Tokens()).add(use)
        for (day, model), use in part.models.items():
            if report.in_window(day):
                report.models.setdefault(model, Tokens()).add(use)
        report.events += part.events
    _parts = parts
    report.events.sort(key=attrgetter("at"))  # each part's are in order: quick
    from . import history  # its days are made from a count: imported here, not at the top

    try:
        history.record(report)  # the days just finished, kept for when their files are gone
    except OSError:
        pass
    return report
