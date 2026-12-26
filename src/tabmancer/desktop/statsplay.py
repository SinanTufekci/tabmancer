"""What the stats' Teams tab plays (statsspace.py draws it): the period cut at any moment. How much every session had
used by then, its time at work, its models, tools and projects, for one head, a team or all of them, and where each
head and each team is on the stage. No widgets here: the counting (story_of) runs off the window's thread.

Time is in hours of the clock since the period's first midnight: day 2, 14:30 is 62.5. The days only the history has
(their files are gone) are in the heads too where it kept whose they were; where it kept a sum alone, that counts in
the whole, spread over its day."""

from __future__ import annotations

import copy
import math
import zlib
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import accumulate

from .. import context, stats
from ..sessions import Session, folder_key
from ..teamstats import PeriodUse, since_words
from ..tokens import ALONE_SECONDS, IDLE_SECONDS, Day, Report, Tokens
from .graphspace import LONE_TINT, LONE_TINTS

HOUR, DAY = 3600.0, 24.0
JUST = 1.6  # hours: one that worked this short a while ago is drawn at work
ALONE, UNKNOWN = "on your own", "not listed any more"  # the groups that are no team
NAMELESS, FADED = "no names kept", "#5c616b"  # what only a day's sum was kept of
PLACES = 12  # projects with a group of their own; the smaller ones stand together, a head each
HEADS = 14  # heads of a project's own; its smaller sessions are one more: many small ones leave no room to tell sizes by
UNPLACED = "project not kept"  # by project: what nobody kept that of
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class Series:
    """Amounts by the hour, summed up: how much there was by any moment, an hour's own amount coming evenly."""

    __slots__ = ("hours", "sums")

    def __init__(self, bins: Mapping[int, float]) -> None:
        self.hours = sorted(bins)
        self.sums = [0, *accumulate(bins[h] for h in self.hours)]

    def at(self, t: float) -> float:
        i = bisect_left(self.hours, t)
        if not i:
            return 0
        over = self.hours[i - 1] + 1 - t
        return self.sums[i] - (self.sums[i] - self.sums[i - 1]) * over if over > 0 else self.sums[i]

    def just(self, t: float, hours: float = JUST) -> bool:
        """Whether some of it came in the last hours before t."""
        i = bisect_left(self.hours, t)
        return bool(i) and t - self.hours[i - 1] <= hours


@dataclass
class Part:
    """One session's own amounts in the period, hour by hour; or a day's that only the history has."""

    project: str = ""  # its folder's key
    projects: dict[str, Counter] | None = None  # a day of several
    tokens: Counter = field(default_factory=Counter)
    cache: Counter = field(default_factory=Counter)
    models: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    tools: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    spans: list[tuple[float, float]] = field(default_factory=list)  # at work, in hours


@dataclass
class Facts:
    """What the right side says of a head, a team or everything, at one moment."""

    tokens: int
    cache: int
    seconds: float
    sessions: int
    days: int  # worked on
    models: list[tuple[str, float]]  # most first, as shares of the tokens whose model is known
    tools: list[tuple[str, int]]
    projects: list[tuple[str, str, int]]  # (folder's key, name, tokens)
    longest: tuple[int, float] | None  # the longest day: which, its seconds
    streak: int
    busiest: tuple[int, int] | None  # weekday, hour


class Tally:
    """Some sessions together: what they had come to by any moment."""

    def __init__(self, parts: Iterable[Part], names: Mapping[str, str], first: date, days: int,
                 kept: Mapping[int, Day] | None = None, week: list[list[float]] | None = None,
                 extra: Iterable[tuple[int, int]] = ()) -> None:
        parts = list(parts)
        self.first, self.days, self.names, self.kept = first, days, names, dict(kept or {})
        tokens, cache = Counter(), Counter()
        models, tools, projects = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
        for part in parts:
            tokens.update(part.tokens)
            cache.update(part.cache)
            for key, bins in ({part.project: part.tokens} if part.projects is None else part.projects).items():
                projects[key].update(bins)
            for mine, whole in ((part.models, models), (part.tools, tools)):
                for name, bins in mine.items():
                    whole[name].update(bins)
        self.tokens, self.cache = Series(tokens), Series(cache)
        self.models, self.tools, self.projects = ({name: Series(bins) for name, bins in kind.items()}
                                                  for kind in (models, tools, projects))
        self.extra = extra = list(extra)  # sessions only the history has: (the first one's hour, how many), at the end of parts
        own = parts[: len(parts) - len(extra)]
        self.past = parts[len(own):]
        self.begins = sorted([min(part.tokens) for part in own if part.tokens]
                             + [hour for hour, many in extra for _ in range(many)])
        self.spans = merged(span for part in parts for span in part.spans)
        self.starts = [begin for begin, _ in self.spans]
        self.worked = [0.0, *accumulate(end - begin for begin, end in self.spans)]
        self.slots: list[tuple[int, float]] = []  # hour of the period -> how much of it at work
        for begin, end in self.spans:
            while begin < end:
                stop = min(end, math.floor(begin) + 1.0)
                self.slots.append((int(begin), stop - begin))
                begin = stop
        self.week = week  # the whole period's time at work by weekday and hour, where the counter has it
        self.high: tuple[float, tuple] | None = None  # the records last asked for, and when they stood so

    def hours(self, t: float) -> float:
        """At work by then, its sessions side by side counted once."""
        i = bisect_left(self.starts, t)
        return self.worked[i] - max(0.0, self.spans[i - 1][1] - t) if i else 0.0

    def shares(self, t: float) -> list[tuple[Day, float]]:
        """The history's days that had begun, and how much of each was over."""
        return [(day, min(1.0, (t - i * DAY) / DAY)) for i, day in self.kept.items() if t > i * DAY]

    def used(self, t: float) -> int:
        return round(self.tokens.at(t))

    def day_seconds(self, t: float) -> list[int]:
        """The time at work on each day begun by then, in whole seconds as it was counted: a hair less than a minute
        would be told as one less."""
        out = []
        for i in range(min(self.days, math.ceil(t / DAY))):
            hours = self.hours(min(t, (i + 1) * DAY)) - self.hours(i * DAY)
            if i in self.kept:
                hours += self.kept[i].seconds / HOUR * min(1.0, (t - i * DAY) / DAY)
            out.append(round(hours * HOUR))
        return out

    def records(self, t: float) -> tuple[int, tuple[int, float] | None, int, tuple[int, int] | None]:
        """Days worked, the longest day, days in a row, the busiest hour of the week: as they stood by then."""
        if self.high is not None and self.high[0] == t:
            return self.high[1]
        worked = self.day_seconds(t)
        marks = [self.tokens.at(i * DAY) for i in range(len(worked))] + [self.tokens.at(t)]
        on = [1.0 if much or marks[i + 1] > marks[i] else 0.0 for i, much in enumerate(worked)]
        top = max(range(len(worked)), key=worked.__getitem__, default=0)
        week: Counter[tuple[int, int]] = Counter()
        monday = self.first.weekday()
        for hour, much in self.slots:
            if hour >= t:
                break
            week[((hour // 24 + monday) % 7, hour % 24)] += much
        for i, day in self.kept.items():
            if t >= (i + 1) * DAY:
                for hour, seconds in enumerate(day.hours[:24]):
                    if seconds:
                        week[((i + monday) % 7, hour)] += seconds / HOUR
        if self.week is not None and self.slots and t >= self.slots[-1][0] + 1:  # as the other pages say it
            week = Counter({(d, h): much for d, row in enumerate(self.week) for h, much in enumerate(row) if much})
        # of two alike the earlier in the week, as stats.records has it
        busiest = max(sorted(week), key=week.__getitem__) if week else None
        out = (int(sum(on)), (top, worked[top]) if worked and worked[top] else None,
               stats.streak(on, [Tokens()] * len(on))[0], busiest)
        self.high = (t, out)
        return out

    def at(self, t: float) -> Facts:
        kept = self.shares(t)
        models, tools, projects = ({name: series.at(t) for name, series in kind.items()}
                                   for kind in (self.models, self.tools, self.projects))
        known = sum(models.values()) or 1
        days, longest, streak, busiest = self.records(t)
        return Facts(self.used(t), round(self.cache.at(t)),
                     round(self.hours(t) * HOUR + sum(day.seconds * share for day, share in kept)),
                     bisect_left(self.begins, t) + sum(day.sessions for day, _ in kept), days,
                     [(context.short_model(name), much / known) for name, much in ranked(models)],
                     [(name, round(much)) for name, much in ranked(tools)],
                     [(key, self.names.get(key, "?"), round(much)) for key, much in ranked(projects)],
                     longest, streak, busiest)


def ranked(amounts: Mapping[str, float]) -> list[tuple[str, float]]:
    return sorted(((name, much) for name, much in amounts.items() if much >= 0.5), key=lambda row: -row[1])


def merged(spans: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for begin, end in sorted(spans):
        if out and begin <= out[-1][1]:
            if end > out[-1][1]:
                out[-1] = (out[-1][0], end)
        else:
            out.append((begin, end))
    return out


# --- who is on the stage -------------------------------------------------------------------------------------


@dataclass
class Head:
    """A member of a team, or a session of your own. x, y: from its group's middle; r: with all it used."""

    key: str
    name: str
    tally: Tally
    total: int
    cli: str = "claude"
    tint: str = LONE_TINT
    lead: bool = False
    session: str = ""  # the one to show in the list; "" where none is there any more
    project: str = ""
    who: str = ""  # "team/member"
    x: float = 0.0
    y: float = 0.0
    r: float = 0.0

    @property
    def face(self) -> str:
        """Whose face it is (facemarks)."""
        return self.who or self.session or self.key


@dataclass
class Group:
    """A team, or the sessions that were no team's. x, y: its middle on the stage."""

    key: str
    name: str
    tint: str
    heads: list[Head]
    tally: Tally
    total: int
    team: bool = True
    over: float = math.inf  # when a removed team's last day was over: its heads sleep from then on
    days: dict[int, int] = field(default_factory=dict)  # tokens on each day
    x: float = 0.0
    y: float = 0.0
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # round its heads: left, top, right, bottom
    place: bool = False  # a project: its sessions are its heads, each with its own name


@dataclass
class Story:
    first: date
    days: int
    end: float  # the period's last moment: now
    whole: Tally
    groups: list[Group]  # the teams, most tokens first, then what was no team's
    bars: list[list[tuple[str, str, int]]]  # each day's tokens from the bottom up: whose, its colour, how many
    nameless: int = 0  # tokens only a day's sum was kept of
    note: str = ""  # since when teams and hours are known, where that is not all of it
    start: int = 0  # the first day shown: all time begins with the first one that has a token
    rest: str = NAMELESS  # what the nameless tokens are called

    def day(self, index: int) -> date:
        return self.first + timedelta(days=index)

    def heads(self) -> Iterable[tuple[Group, Head]]:
        return ((group, head) for group in self.groups for head in group.heads)

    def find(self, key: str) -> tuple[Group, Head | None] | None:
        """A group's or a head's key -> the group, and the head."""
        for group in self.groups:
            if group.key == key:
                return group, None
            for head in group.heads:
                if head.key == key:
                    return group, head
        return None


def clock(at: float, first: int) -> float:
    """A moment (epoch seconds) in hours of the clock since the period's first midnight."""
    local = datetime.fromtimestamp(at)
    return (local.toordinal() - first) * DAY + local.hour + local.minute / 60 + local.second / HOUR


def parts_of(report: Report, sessions: dict[str, Session], tagged: Callable[[str, str], str]) -> dict[str, Part]:
    """Every session of the period, hour by hour."""
    first = report.first.toordinal()
    out: dict[str, Part] = {}
    before: dict[str, tuple[int, float]] = {}
    for event in report.window_events():  # oldest first
        part = out.get(event.session)
        if part is None:
            part = out[event.session] = Part(folder_key(stats.folder_of(event.session, report, sessions)))
        t = clock(event.at, first)
        hour, total = int(t), event.use.total
        if total:
            part.tokens[hour] += total
            part.cache[hour] += event.use.cache_read
            part.models[event.model][hour] += total
        for name in event.tools:
            part.tools[tagged(name, stats.cli_of(event.session, report))][hour] += 1
        # a reply stands for the stretch back to the one before it, as tokens._spans has it
        gap = event.at - before[event.session][0] if event.session in before else math.inf
        since = gap if gap <= IDLE_SECONDS else ALONE_SECONDS
        part.spans.append((max(0.0, t - since / HOUR), t))
        before[event.session] = (event.at, t)
    for part in out.values():
        part.spans = merged(part.spans)
    return out


def fitted(told: Mapping[int, float], total: float, hours: range) -> Counter:
    """A day's amount by the hour, `total` in all: where the hours told say less the rest comes evenly over the day,
    where they say more they are cut down alike."""
    known = sum(told.values())
    if known > total:
        return Counter({hour: much * total / known for hour, much in told.items()})
    out = Counter(told)
    if total > known:
        for hour in hours:
            out[hour] += (total - known) / len(hours)
    return out


def kept_whole(report: Report, end: float) -> list[Part]:
    """The history's days as the whole has them: each day's own sums, at the hours its members' work was, or a team
    would have done more than everyone at some moment of the day."""
    out = []
    for ordinal, day in sorted(report.archive.items()):
        i = ordinal - report.first.toordinal()
        if not 0 <= i < report.days:
            continue
        hours = hours_of_day(i, end)
        cut = Report(report.first, report.days, archive={ordinal: day})
        rows = [part for part, *_ in kept_parts(cut, end).values()]
        tokens, cache, models, folders = Counter(), Counter(), defaultdict(Counter), defaultdict(Counter)
        for row in rows:
            tokens.update(row.tokens)
            cache.update(row.cache)
            folders[row.project].update(row.tokens)
            for name, bins in row.models.items():
                models[name].update(bins)
        sums: Counter[str] = Counter()
        for folder, (use, _, _) in day.projects.items():
            sums[folder_key(folder)] += use.total
        calls: Counter[str] = Counter()
        for name, count in day.tools.items():
            calls[stats.tool_group(name)] += count
        out.append(Part(
            tokens=fitted(tokens, day.use.total, hours), cache=fitted(cache, day.use.cache_read, hours),
            projects={key: fitted(folders.get(key, {}), much, hours) for key, much in sums.items()},
            models={name: fitted(models.get(name, {}), use.total, hours) for name, use in day.models.items()},
            tools={name: fitted({}, count, hours) for name, count in calls.items()}))
    return out


def hours_of_day(day: int, end: float) -> range:
    """A day's hours in the period: all 24, or those before its end."""
    return range(int(day * DAY), max(int(day * DAY) + 1, min(int((day + 1) * DAY), math.ceil(end))))


def kept_parts(report: Report, end: float) -> dict[tuple[str, str, str], tuple[Part, dict[int, Day], str, int]]:
    """What the history kept of each member's days, and of each project's outside teams: (team, its folder's key,
    member) or ("", "", the project's folder's key) -> its amounts, its time at work by day, its CLI, its sessions."""
    out: dict[tuple[str, str, str], tuple[Part, dict[int, Day], str, int]] = {}
    for ordinal, day in sorted(report.archive.items()):
        i = ordinal - report.first.toordinal()
        if day.teams is None or not 0 <= i < report.days:
            continue
        for row in day.teams["rows"]:
            folder = folder_key(row["folder"])
            key = (row["team"], folder_key(row["at"]), row["member"]) if row["team"] else ("", "", folder)
            part, days, cli, count = out.get(key) or (Part(folder), {}, row["cli"], 0)
            whole = sum(row["hours"].values()) or 1
            time = days.setdefault(i, Day())
            time.seconds += row["seconds"]
            used = sum(row["use"])
            for at, tokens in fitted({i * 24 + int(hour): n for hour, n in row["hours"].items()}, used, hours_of_day(i, end)).items():
                part.tokens[at] += tokens
                part.cache[at] += row["use"][2] * tokens / (used or 1)
                part.models[row["model"]][at] += tokens
            for hour, tokens in row["hours"].items():
                time.hours[int(hour)] += row["seconds"] * tokens / whole
            out[key] = part, days, cli, count + row["sessions"]
    return out


def stories_of(report: Report, sessions: dict[str, Session], use: PeriodUse, tints: Mapping[str, str],
               hues: Mapping[str, str]) -> dict[str, Story]:
    """The period to play, by "teams" and by "projects". tints: a team's name -> its colour, hues: a project's folder
    key -> its. Off the window's thread: it goes over every reply."""
    report = copy.copy(report)
    report.archive = use.archive  # of a day the files tell some of, only the members' work they do not tell
    many = len(set(report.clis.values())) > 1  # then a tool is told with its CLI, as on the other pages

    def tagged(name: str, cli: str) -> str:
        return stats.tool_label(stats.tool_group(name), cli) if many else stats.tool_group(name)

    parts = parts_of(report, sessions, tagged)
    last = max((max(part.tokens) for part in parts.values() if part.tokens), default=0)  # some only have tool calls
    end = min(report.days * DAY, max(last, use.now) + 1.0)
    old = kept_parts(report, end)
    names = {key: name for key, name, _ in use.projects}
    first = report.first.toordinal()

    def tally(ids: Iterable[str], keys: Iterable[tuple[str, str, str]] = (), days: dict[int, Day] | None = None) -> Tally:
        keys = [key for key in keys if key in old]
        if days is None:
            days = old[keys[0]][1] if keys else {}
        return Tally([*(parts[sid] for sid in ids if sid in parts), *(old[key][0] for key in keys)], names,
                     report.first, report.days, days, extra=[(min(old[key][0].tokens, default=0), old[key][3]) for key in keys])

    groups = []
    for team in use.teams:
        tint, at, heads = tints.get(team.name, LONE_TINT), folder_key(team.folder), []
        for m in team.members:
            own = tally(m.ids, [(team.name, at, m.name)])
            sid = next((sid for sid in m.ids if use.sessions[sid].known), "")
            heads.append(Head(f"{team.key}/{m.name}", m.name, own, m.use.total, m.cli, tint, m.lead, sid,
                              who=f"{team.name}/{m.name}"))
        walls: dict[int, Day] = {}  # its members side by side counted once: kept for the team, not to be summed
        for ordinal, day in report.archive.items():
            for row in day.teams["walls"] if day.teams else ():
                if row["team"] == team.name and folder_key(row["at"]) == at:
                    walls[ordinal - first] = Day(seconds=row["seconds"], hours=[row["seconds"] * much for much in shares(
                        [old[key][1][ordinal - first].hours for key in old if key[:2] == (team.name, at)
                         and ordinal - first in old[key][1]])])
        whole = tally((sid for m in team.members for sid in m.ids), [(team.name, at, m.name) for m in team.members], walls)
        groups.append(Group(team.key, team.name, tint, heads, whole, team.use.total, True,
                            math.inf if team.saved else (team.last + 1) * DAY, dict(team.days)))
    for name, those in ((ALONE, use.alone), (UNKNOWN, use.unknown)):
        heads = []
        for sid in those.ids:
            one = use.sessions[sid]
            tint = LONE_TINTS[zlib.crc32(one.project.encode("utf-8", "surrogatepass")) % len(LONE_TINTS)] if one.known and one.project else LONE_TINT
            heads.append(Head(sid, one.title if one.known else one.project or sid[:8], tally([sid]), one.use.total, one.cli,
                              tint, session=sid if one.known else "", project=one.project))
        for key, (_, _, cli, count) in old.items() if name == ALONE else ():
            if not key[0]:
                own, project = tally((), [key]), names.get(key[2], "?")
                heads.append(Head(f"kept/{key[2]}", f"{count} earlier" if count > 1 else "an earlier one", own,
                                  own.used(math.inf), cli, LONE_TINTS[zlib.crc32(project.encode("utf-8", "surrogatepass")) % len(LONE_TINTS)],
                                  project=project))
        heads = sorted((h for h in heads if h.total), key=lambda h: -h.total)
        if heads:
            whole = tally(those.ids, [key for key in old if not key[0]] if name == ALONE else (), summed(
                [old[key][1] for key in old if not key[0]]) if name == ALONE else None)
            days = those.days
            if name == UNKNOWN:  # a kept day's rest is no session's: it falls to the nameless
                days = Counter()
                for sid in those.ids:
                    days.update(use.sessions[sid].days)
            groups.append(Group(name, name, LONE_TINT, heads, whole, sum(h.total for h in heads), False, days=dict(days)))
    kept = {ordinal - first: day for ordinal, day in report.archive.items() if 0 <= ordinal - first < report.days}
    told = kept_whole(report, end)
    whole = Tally([*parts.values(), *told], names, report.first, report.days, kept, week=report.activity.slot_seconds,
                  extra=[(0, 0)] * len(told))  # their sessions are counted by the day
    order = [g for g in groups if not g.team] + sorted((g for g in groups if g.team), key=lambda g: (min(g.days, default=0), g.name))
    unnamed = {i: n - sum(g.days.get(i, 0) for g in groups) for i, n in enumerate(use.daily)}
    bars = [[row for row in [(NAMELESS, FADED, unnamed[i]), *((g.name, g.tint, g.days.get(i, 0)) for g in order)] if row[2] > 0]
            for i in range(report.days)]
    start = use.began if use.whole else 0
    places, unplaced = [], Counter()
    for lane in use.project_lanes:
        if not lane.key:
            unplaced.update(lane.days)
            continue
        if not lane.use.total:
            continue
        tint, heads, told = hues.get(lane.key, LONE_TINT), [], Counter()
        with_use = [sid for sid in lane.ids if use.sessions[sid].use.total]  # most tokens first
        folded = with_use[HEADS:] if len(with_use) > HEADS + 1 else []
        for sid in lane.ids:
            one = use.sessions[sid]
            told.update(one.days)
            if one.use.total and sid not in folded:
                name = (one.title if one.known else "") or one.member or sid[:8]
                heads.append(Head(f"{lane.key}/{sid}", " ".join(name.split()), tally([sid]), one.use.total, one.cli, tint,
                                  session=sid if one.known else "", project=lane.name))
        if folded:
            heads.append(Head(f"{lane.key}/smaller", f"{len(folded)} smaller ones", tally(folded),
                              sum(use.sessions[sid].use.total for sid in folded), tint=tint, project=lane.name))
        left = {i: n - told[i] for i, n in lane.days.items() if n > told[i]}
        own = [parts[sid] for sid in lane.ids if sid in parts]
        if left:  # the days whose files are gone, as one head
            past = Part(lane.key)
            for i, n in left.items():
                past.tokens.update(fitted({}, n, hours_of_day(i, end)))
            time = {i: Day(seconds=max(0.0, lane.day_seconds.get(i, 0.0)), hours=[lane.day_seconds.get(i, 0.0) / 24] * 24)
                    for i in left if not told[i]}
            many = max(1, lane.sessions - len(lane.ids))
            begun = (min(past.tokens), many)
            heads.append(Head(f"{lane.key}/earlier", "earlier days", Tally([past], names, report.first, report.days, time, extra=[begun]),
                              sum(left.values()), tint=tint, project=lane.name))
            all_of_it = Tally([*own, past], names, report.first, report.days, time, extra=[begun])
        else:
            all_of_it = Tally(own, names, report.first, report.days)
        heads.sort(key=lambda h: -h.total)
        places.append(Group(f"at/{lane.key}", lane.name, tint, heads, all_of_it, lane.use.total, False, days=dict(lane.days), place=True))
    if len(places) > PLACES + 1:
        def together(those: list[Group]) -> Tally:
            keys = {g.key.removeprefix("at/") for g in those}
            return Tally([part for part in parts.values() if part.project in keys] + [part for g in those for part in g.tally.past],
                         names, report.first, report.days, summed([g.tally.kept for g in those]),
                         extra=[one for g in those for one in g.tally.extra])

        small = places[PLACES:]
        days = Counter()
        for g in small:
            days.update(g.days)
        own = small if len(small) <= HEADS + 1 else small[:HEADS]
        heads = [Head(g.key, g.name, g.tally, g.total, g.heads[0].cli, g.tint, project=g.name) for g in own]
        if len(own) < len(small):
            heads.append(Head("more/smaller", f"{len(small) - len(own)} smaller ones", together(small[HEADS:]),
                              sum(g.total for g in small[HEADS:])))
        heads.sort(key=lambda h: -h.total)
        places = [*places[:PLACES], Group("more", f"{len(small)} more projects", LONE_TINT, heads, together(small),
                                          sum(g.total for g in small), False, days=dict(days), place=True)]
    order = sorted(places, key=lambda g: (g.tint == LONE_TINT, -g.total))
    by_place = [[row for row in [(UNPLACED, FADED, unplaced[i]), *((g.name, g.tint, g.days.get(i, 0)) for g in reversed(order))]
                 if row[2] > 0] for i in range(report.days)]
    return {"teams": Story(report.first, report.days, end, whole, groups, bars,
                           sum(max(0, n) for n in unnamed.values()), since_words(use), start),
            "projects": Story(report.first, report.days, end, whole, places, by_place, sum(unplaced.values()),
                              since_words(use), start, UNPLACED)}


def story_of(report: Report, sessions: dict[str, Session], use: PeriodUse, tints: Mapping[str, str]) -> Story:
    return stories_of(report, sessions, use, tints, {})["teams"]


def shares(hours: list[list[float]]) -> list[float]:
    """Some members' hours of a day together, as shares of the day."""
    out = [sum(at) for at in zip(*hours, strict=True)] or [0.0] * 24
    whole = sum(out) or 1.0
    return [much / whole for much in out]


def summed(days: list[dict[int, Day]]) -> dict[int, Day]:
    out: dict[int, Day] = {}
    for one in days:
        for i, day in one.items():
            more = out.setdefault(i, Day())
            more.seconds += day.seconds
            more.hours = [a + b for a, b in zip(more.hours, day.hours, strict=True)]
    return out


# --- where they are ------------------------------------------------------------------------------------------

LARGEST, SMALLEST, LEAST = 56.0, 6.0, 4.6  # pixels: the largest head's radius as room allows, and any head's least
CROWD = 200  # heads
BESIDE = 40.0  # nearer than this two teams are side by side
APART, MARGIN, TITLE = 16.0, 12.0, 56.0  # from ring to ring in a team; round a group; the words under it


def cluster(heads: list[Head], team: bool, radius) -> None:
    """A group's heads round its middle: a team's in rings round its lead, the largest nearest; your own in a
    spiral, the largest inside. A place is for its size at the end: while it plays heads only grow."""
    for head in heads:
        head.r = radius(head.total)
    if not team:
        area = 0.0
        for i, head in enumerate(heads):
            own = (head.r + 6.0) ** 2 * 1.32
            d = math.sqrt(area + own / 2) if i else 0.0
            near = heads[max(0, i - 24):i]  # those it may touch: the last ones out
            for _ in range(60):  # past the largest beside it
                head.x, head.y = math.cos(2.39996 * i) * d, math.sin(2.39996 * i) * d
                if all(math.hypot(head.x - o.x, head.y - o.y) >= head.r + o.r + 6.0 for o in near):
                    break
                d += 3.0
            area += own
        return
    lead = next((h for h in heads if h.lead), heads[0])
    lead.x = lead.y = 0.0
    rest = sorted((h for h in heads if h is not lead), key=lambda h: -h.r)
    out, ring = lead.r, 0
    while rest:
        far = out + rest[0].r + APART
        row: list[tuple[Head, float]] = []
        left = 2 * math.pi
        while rest:
            need = 2 * math.asin(min(1.0, (rest[0].r + APART / 2) / far))
            if need > left and row:
                break
            left -= need
            row.append((rest.pop(0), need))
        spare = max(0.0, left) / len(row)
        at = -math.pi * 0.82 + ring * 0.35 - (row[0][1] + spare) / 2
        for head, need in row:
            at += (need + spare) / 2
            head.x, head.y = math.cos(at) * far, math.sin(at) * far
            at += (need + spare) / 2
        out = far + max(h.r for h, _ in row)
        ring += 1


def pack(sizes: list[tuple[float, float]], aspect: float, tints: list[str] | None = None) -> list[tuple[float, float]]:
    """Boxes (width, height) -> where the middle of each goes: the first in the middle, each next against one that
    is there, as near to the middle as it finds room (nearer counts sideways as the stage is wide). tints: two of one
    colour are not put side by side, as long as there is another place."""
    placed: list[tuple[float, float, float, float]] = []
    out = []
    for n, (w, h) in enumerate(sizes):
        same = [placed[i] for i in range(n) if tints and tints[i] == tints[n]]
        first = None
        spots = [(0.0, 0.0)] if not placed else []
        for x0, y0, x1, y1 in placed:
            for x in (x0 - w / 2, x1 + w / 2):
                spots += [(x, y) for y in (y0 + h / 2, y1 - h / 2, (y0 + y1) / 2, 0.0) if y0 - h / 2 < y < y1 + h / 2]
            for y in (y0 - h / 2, y1 + h / 2):
                spots += [(x, y) for x in (x0 + w / 2, x1 - w / 2, (x0 + x1) / 2, 0.0) if x0 - w / 2 < x < x1 + w / 2]
        spots.sort(key=lambda s: (s[0] / aspect) ** 2 + s[1] ** 2)
        for x, y in spots:
            a, b, c, d = x - w / 2 + 0.01, y - h / 2 + 0.01, x + w / 2 - 0.01, y + h / 2 - 0.01
            if not any(a < x1 and c > x0 and b < y1 and d > y0 for x0, y0, x1, y1 in placed):
                first = first or (x, y)
                if not any(a - BESIDE < x1 and c + BESIDE > x0 and b - BESIDE < y1 and d + BESIDE > y0
                           for x0, y0, x1, y1 in same):
                    first = x, y
                    break
        x, y = first
        placed.append((x - w / 2, y - h / 2, x + w / 2, y + h / 2))
        out.append((x, y))
    return out


def lay(story: Story, width: float, height: float, wide_of=lambda name: 8.0 * len(name)) -> tuple[float, float, float, float]:
    """Puts every head on a stage this large, the heads as large as all of them fit; returns the box they take.
    wide_of: how wide a group's name is, in pixels."""
    groups = story.groups
    if not groups:
        return (0.0, 0.0, 0.0, 0.0)
    most = max(head.total for _, head in story.heads()) or 1

    def attempt(large: float, aspect: float) -> tuple[float, float, float, float]:
        def radius(total: int) -> float:
            return max(LEAST, large * math.sqrt(total / most))

        sizes, middles = [], []
        for group in groups:
            cluster(group.heads, group.team, radius)
            x0 = min(h.x - h.r for h in group.heads)
            y0 = min(h.y - h.r * (1.6 if h.lead else 1.0) for h in group.heads)  # a lead's antenna
            x1, y1 = (max(at) for at in zip(*((h.x + h.r, h.y + h.r) for h in group.heads), strict=True))
            group.box = (x0, y0, x1, y1)
            wide = max(x1 - x0, wide_of(group.name)) + 2 * MARGIN
            sizes.append((wide, y1 - y0 + TITLE + 2 * MARGIN))
            middles.append(((x0 + x1) / 2, (y0 + y1 + TITLE) / 2))
        for group, (x, y), (mx, my) in zip(groups, pack(sizes, aspect, [g.tint if g.team else g.key for g in groups]), middles, strict=True):
            group.x, group.y = x - mx, y - my
        spots = [(g.x + mx, g.y + my, w, h) for g, (mx, my), (w, h) in zip(groups, middles, sizes, strict=True)]
        return (min(x - w / 2 for x, _, w, _ in spots), min(y - h / 2 for _, y, _, h in spots),
                max(x + w / 2 for x, _, w, _ in spots), max(y + h / 2 for _, y, _, h in spots))

    shape = width / max(1.0, height)

    def fits(large: float, stretch: float) -> bool:
        x0, y0, x1, y1 = attempt(large, shape * stretch)
        return x1 - x0 <= width and y1 - y0 <= height

    best = (SMALLEST, 1.0)
    crowded = sum(len(group.heads) for group in groups) > CROWD
    # few groups, or long ones, may fit better packed wider or narrower; a crowd is packed once, it takes its time
    for stretch in (1.0,) if crowded else (1.0, 1.5, 0.75, 2.2):
        low, high = best[0] * (1.0 if stretch == 1.0 else 1.05), LARGEST
        if low >= high or not fits(low, stretch):
            continue
        best = low, stretch
        for _ in range(4 if crowded else 5):
            large = (low + high) / 2
            if fits(large, stretch):
                low, best = large, (large, stretch)
            else:
                high = large
    return attempt(best[0], shape * best[1])
