"""Every day's work kept, so the stats can look back further than the session files go.

Claude Code deletes a session's transcript some weeks after it was last used (cleanupPeriodDays,
30 by default), and the token counts went with it. So each finished day is kept here as a summary
(history.json in tabmancer's folder): its tokens by model and by project folder, the time at work
and in which hours, the sessions and the tools, and whose work it was (team and member). A day is written
once it is over, and again only if a later count finds more in it; a few kilobytes a day. A few numbers more,
who said how much and how many worked at once, take a slow read of the transcripts: wraptell.keep adds them.

The days before tabmancer kept any come from Claude Code's own record, ~/.claude/stats-cache.json,
which its /stats command keeps (an internal format, read with care: anything unexpected in it is
left out). It has, per day, the tokens by model (not split into cache reads, writes and the rest)
and the sessions and tool calls; that is all such a day shows.

history.attach(report) puts the kept days into a count where its files no longer tell the whole day: what the
files still tell stays theirs, sessions and names and all, and only what is missing comes from the history.
collect() counts a period with them, or all of it (days=None).
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import date

from . import tokens
from .config import config_dir, locked, read_json, write_json
from .sessions import claude_dir, find_sessions, folder_key
from .tokens import Day, Report, Tokens, cut

FILE = "history.json"
FORMAT = 1
CLAUDE_STATS = "stats-cache.json"
BROKEN = "history-broken.json"
_writing = threading.Lock()
CLAUDE_TAKES_OVER = 0.5  # a day of Claude Code's record stands in when the files left hold less than this of it


# --- kept as JSON -------------------------------------------------------------------------------

def _counts(use: Tokens) -> list[int]:
    return [use.input, use.cache_write, use.cache_read, use.output, use.unsplit]


def _number(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _seconds(value) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0.0


def _use(counts) -> Tokens:
    values = [_number(v) for v in counts[:5]] if isinstance(counts, list) else []
    return Tokens(*values)


def _to_json(day: Day) -> dict:
    return {"use": _counts(day.use), "models": {m: _counts(u) for m, u in day.models.items()},
            "projects": {f: [_counts(u), n, round(s)] for f, (u, n, s) in day.projects.items()},
            "seconds": round(day.seconds), "hours": [round(h) for h in day.hours], "sessions": day.sessions,
            "tools": day.tools, "calls": day.calls, "source": day.source} | (
                {} if day.teams is None else {"teams": day.teams}) | ({} if day.said is None else {"said": day.said})


def _teams(data) -> dict | None:
    """Whose work a kept day was (teamstats.kept), as far as it reads; None: the day was kept without."""
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        return None

    def of(entry: dict, *names: str) -> dict:
        return {name: str(entry.get(name) or "") for name in names}

    walls = data.get("walls") if isinstance(data.get("walls"), list) else []
    return {"rows": [of(row, "team", "at", "member", "cli", "model", "folder") | {
                "use": _counts(_use(row.get("use"))), "seconds": _seconds(row.get("seconds")),
                "sessions": _number(row.get("sessions")),
                "hours": {hour: _number(n) for hour, n in (row["hours"] if isinstance(row.get("hours"), dict) else {}).items()
                          if hour.isdecimal() and int(hour) < 24}} for row in data["rows"] if isinstance(row, dict)],
            "walls": [of(wall, "team", "at") | {"seconds": _seconds(wall.get("seconds"))}
                      for wall in walls if isinstance(wall, dict)]}


def _from_json(data) -> Day | None:
    if not isinstance(data, dict):
        return None
    models = data.get("models") if isinstance(data.get("models"), dict) else {}
    projects = data.get("projects") if isinstance(data.get("projects"), dict) else {}
    hours = data.get("hours") if isinstance(data.get("hours"), list) else []
    tools = data.get("tools") if isinstance(data.get("tools"), dict) else {}
    return Day(
        use=_use(data.get("use")),
        models={str(m): _use(c) for m, c in models.items()},
        projects={str(f): (_use(v[0]), _number(v[1]), _seconds(v[2])) for f, v in projects.items()
                  if isinstance(v, list) and len(v) >= 3},
        seconds=_seconds(data.get("seconds")),
        hours=([_seconds(h) for h in hours[:24]] + [0.0] * 24)[:24],
        sessions=_number(data.get("sessions")),
        tools={str(name): _number(n) for name, n in tools.items() if _number(n)},
        calls=_number(data.get("calls")),
        source="claude" if data.get("source") == "claude" else "tabmancer",
        teams=_teams(data.get("teams")),
        said={str(name): _number(n) for name, n in data["said"].items()} if isinstance(data.get("said"), dict) else None)


def load() -> dict[int, Day]:
    """tabmancer's own days, by day ordinal."""
    saved = read_json(FILE)
    if not isinstance(saved, dict) or saved.get("format") != FORMAT or not isinstance(saved.get("days"), dict):
        return {}
    out = {}
    for stamp, data in saved["days"].items():
        try:
            ordinal = date.fromisoformat(str(stamp)).toordinal()
        except ValueError:
            continue
        day = _from_json(data)
        if day is not None:
            out[ordinal] = day
    return out


def _readable() -> bool:
    """Whether load() told all there is: a file that is there and could not be read (held for a moment, or a newer
    tabmancer's) reads as no days, and saved over, every day kept would be gone. One that is no JSON is put aside."""
    path = config_dir() / FILE
    saved = read_json(FILE)
    if isinstance(saved, dict) and saved.get("format") == FORMAT and isinstance(saved.get("days"), dict):
        return True
    if not os.path.lexists(path):
        return True
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        try:
            os.replace(path, path.with_name(BROKEN))
        except OSError:
            return False
        return True
    except OSError:
        pass
    return False


def _change(put: Callable[[dict[int, Day]], None]) -> bool:
    """The days kept, changed by put, one at a time in all of tabmancer; False, and all of it as it was, where the
    file cannot be read or had now."""
    try:
        with _writing, locked(FILE):
            if not _readable():
                return False
            days = load()
            put(days)
            save(days)
    except OSError:  # Busy too
        return False
    return True


def save(days: dict[int, Day]) -> None:
    write_json(FILE, {"format": FORMAT, "days": {date.fromordinal(o).isoformat(): _to_json(d)
                                                 for o, d in sorted(days.items())}}, indent=None)


def record(report: Report) -> bool:
    """The finished days of a count into the history: a day new there, or one the count finds more
    in than was kept (its files only grow, until Claude Code deletes them). Each with whose work it was
    (teamstats.kept: a session's name goes with its files), a day kept before that was, too, while its files
    still tell all of it. True when it changed."""
    if not _readable():
        return False  # what is kept cannot be compared with
    today = date.today().toordinal()
    days = load()
    fresh: list[int] = []
    for index, use in enumerate(report.daily()):
        ordinal = report.first.toordinal() + index
        if ordinal >= today or ordinal in report.archive or not use.total:
            continue
        kept = days.get(ordinal)
        if kept is not None and kept.source == "tabmancer" and (
                kept.use.total > use.total or kept.use.total == use.total and kept.teams is not None):
            continue
        fresh.append(ordinal)
    if not fresh:
        return False
    from . import teamstats  # it counts with this module's days: imported here, not at the top

    named = teamstats.kept(report, fresh, {s.session_id: s for s in find_sessions(report.days, quick=True)})

    def put(days: dict[int, Day]) -> None:
        for ordinal in fresh:
            days[ordinal] = report.day(ordinal)
            days[ordinal].teams = named[ordinal]

    return _change(put)


def keep_said(said: dict[int, dict[str, int]]) -> None:
    """The few numbers of these days (wraptell.of_days), to the days already kept."""

    def put(days: dict[int, Day]) -> None:
        for ordinal, numbers in said.items():
            if ordinal in days:
                days[ordinal].said = numbers

    _change(put)


# --- Claude Code's own record ----------------------------------------------------------------

def claude_days() -> dict[int, Day]:
    """The days in Claude Code's stats-cache.json: tokens by model (unsplit), sessions, tool calls."""
    try:
        data = json.loads((claude_dir() / CLAUDE_STATS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[int, Day] = {}

    def day_of(entry) -> Day | None:
        if not isinstance(entry, dict):
            return None
        try:
            ordinal = date.fromisoformat(str(entry.get("date"))).toordinal()
        except ValueError:
            return None
        return out.setdefault(ordinal, Day(source="claude"))

    for entry in data.get("dailyModelTokens") if isinstance(data.get("dailyModelTokens"), list) else []:
        day = day_of(entry)
        models = entry.get("tokensByModel") if day is not None else None
        for model, count in (models.items() if isinstance(models, dict) else ()):
            if _number(count):
                use = Tokens(unsplit=_number(count))
                day.models.setdefault(str(model), Tokens()).add(use)
                day.use.add(use)
    for entry in data.get("dailyActivity") if isinstance(data.get("dailyActivity"), list) else []:
        day = day_of(entry)
        if day is not None:
            day.sessions = _number(entry.get("sessionCount"))
            day.calls = _number(entry.get("toolCallCount"))
    return out


# --- in a count ------------------------------------------------------------------------------

def kept_days() -> dict[int, Day]:
    """Every day known from before: tabmancer's own, and Claude Code's where tabmancer has none."""
    return claude_days() | load()


def first_day() -> date | None:
    known = [o for o, d in kept_days().items() if d.use.total or d.sessions]
    return date.fromordinal(min(known)) if known else None


def _less(kept: Tokens, counted: Tokens) -> Tokens:
    return Tokens(*(max(0, a - b) for a, b in zip(_counts(kept), _counts(counted), strict=True)))


def _within(parts: dict[str, Tokens], most: int) -> dict[str, Tokens]:
    """The parts, together no more than `most`: one the files tell more of than was kept (a session that has moved
    to another folder since) leaves too much for the others. The empty ones left out."""
    numbers = iter(cut([n for use in parts.values() for n in _counts(use)], most))
    cut_down = {name: Tokens(*(next(numbers) for _ in range(5))) for name in parts}
    return {name: use for name, use in cut_down.items() if use.total}


def missing(kept: Day, counted: Day) -> Day:
    """What a kept day has that its files do not tell any more; `counted`: what they do. The two together come to
    the day as it was kept, and nothing is less than none."""
    if kept.source == "claude":  # its tokens are not split, so the files' are not either
        plain = {model: Tokens(unsplit=use.total) for model, use in counted.models.items()}
        counted = replace(counted, use=Tokens(unsplit=counted.use.total), models=plain)
    most = max(0, kept.use.total - counted.use.total)
    use = _within({"": _less(kept.use, counted.use)}, most).get("", Tokens())
    models = _within({m: _less(u, counted.models.get(m, Tokens())) for m, u in kept.models.items()}, most)
    told: dict[str, tuple[Tokens, int, float]] = {}
    for folder, (used, count, seconds) in counted.projects.items():
        had = told.get(folder_key(folder), (Tokens(), 0, 0.0))
        both = Tokens(*_counts(had[0]))
        both.add(used)
        told[folder_key(folder)] = (both, had[1] + count, had[2] + seconds)
    left = {folder: (_less(used, told[folder_key(folder)][0]), max(0, count - told[folder_key(folder)][1]),
                     _over(seconds, told[folder_key(folder)][2])) if folder_key(folder) in told else (used, count, seconds)
            for folder, (used, count, seconds) in kept.projects.items()}
    shares = _within({folder: used for folder, (used, _, _) in left.items()}, most)
    seconds = _over(kept.seconds, counted.seconds)
    hours = [_over(a, b) for a, b in zip(kept.hours, counted.hours, strict=True)]
    spread = min(1.0, seconds / sum(hours)) if any(hours) else 1.0
    return Day(
        use=use, models=models,
        projects={folder: (shares.get(folder, Tokens()), count, spent) for folder, (_, count, spent) in left.items()
                  if folder in shares or count or spent},
        seconds=seconds, hours=[h * spread for h in hours], sessions=max(0, kept.sessions - counted.sessions),
        tools={name: n for name, had in kept.tools.items() if (n := had - counted.tools.get(name, 0)) > 0},
        calls=max(0, kept.calls - sum(counted.tools.values())) if kept.calls else 0,
        source=kept.source, teams=kept.teams, said=kept.said, part=True)


def _over(kept: float, counted: float) -> float:
    """The seconds over what the files tell; under one is only the rounding of what was kept."""
    return kept - counted if kept - counted >= 1 else 0.0


def attach(report: Report, kept: dict[int, Day] | None = None) -> Report:
    """The kept days into a count, where its files tell less of the day than was kept: all of a day whose files are
    gone, and of one they tell some of only what is missing. Today is always the files'."""
    kept = kept_days() if kept is None else kept
    today = date.today().toordinal()
    first, last = report.first.toordinal(), report.last.toordinal()
    daily = report.daily()
    taken: dict[int, Day] = {}
    for ordinal, day in kept.items():
        if not first <= ordinal <= last or ordinal >= today:
            continue
        counted = daily[ordinal - first].total
        if day.source == "claude":
            if day.use.total and counted < day.use.total * CLAUDE_TAKES_OVER or not counted and day.sessions:
                taken[ordinal] = day
        elif day.use.total > counted:
            taken[ordinal] = day
    if not taken:
        return report
    told = {ordinal for _, ordinal in report.cells} | set(report.by_day)
    report.archive = {ordinal: missing(day, report.day(ordinal)) if ordinal in told else day
                      for ordinal, day in taken.items()}
    models: dict[str, Tokens] = {}
    for event in report.window_events():
        if event.use.total:
            models.setdefault(event.model, Tokens()).add(event.use)
    for day in report.archive.values():
        for model, use in day.models.items():
            models.setdefault(model, Tokens()).add(use)
    report.models = models
    report.__dict__.pop("activity", None)  # counted again, with the kept days
    return report


def collect(days: int | None) -> Report:
    """A count of the last `days` days with the kept days in it; None: all of it, from the first
    day anything was kept or Claude Code recorded."""
    whole = days is None
    if whole:
        first = first_day()
        days = max((date.today() - first).days + 1 if first else 1, 1)
    report = attach(tokens.collect(days))
    report.whole = whole
    return report

