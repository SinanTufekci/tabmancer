"""A finished week, or the last four of them, told from what is counted: tell() makes the Story the shows of tabmancer
Wrapped draw (wrapstory.py). told() does all of it (the count, the album), off the window's thread.

What it says is counted here and nowhere else guessed: a fact the files no longer tell comes from the history's days
(of_days: the few numbers a day kept for this), and one that neither tells is None.

The album (wrapped-weeks.json) keeps each week once it is told: numbers, faces and colours, no names. The weeks before
the first one told are filled in from what is still known of them, once."""

from __future__ import annotations

import bisect
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from . import history, shutdowns, talk, teambus, teams, teamstats, wrapped
from .config import kept_json, write_json
from .sessions import Session, find_sessions, folder_key
from .teamstats import PeriodUse
from .tokens import Report, human
from .wrapstory import DAYS, MONTH, MOST, WEEK, Crew, Face, Past, Step, Story, clock, varied

ALBUM, FORMAT = "wrapped-weeks.json", 1
PLAIN = ("#4db6a8", "#a08ce0", "#9cc05a", "#d48fc0", "#c9b38a", "#8fa8c8")
SPAN = {WEEK: 7, MONTH: 28}
LITTLE = 0.1  # a share of the period that may be missing from a fact before it is not told
OLDEST = 104  # weeks the album goes back the first time: a clock that once stood at 1980 is no reason to tell 2,000
APART = 30 * 60  # seconds: sessions opened again within this of one another came back together
NIGHT, EARLY = frozenset((22, 23, 0, 1, 2, 3, 4)), frozenset((5, 6, 7, 8))
SAID = ("yours", "your_words", "their_words", "questions", "between")

Hues = Callable[[PeriodUse], tuple[Mapping[str, str], Mapping[str, str]]]  # -> a team's name -> its colour, a folder key -> its


def plain_hues(use: PeriodUse) -> tuple[dict[str, str], dict[str, str]]:
    """Colours for whoever has none of Space's to give."""
    crews = {team.name: PLAIN[k % len(PLAIN)] for k, team in enumerate(use.teams)}
    return crews, {lane.key: PLAIN[k % len(PLAIN)] for k, lane in enumerate(use.project_lanes)}


# --- a few numbers a day, for the history ---------------------------------------------------------------------

def of_days(report: Report, ordinals: Iterable[int]) -> dict[int, dict[str, int]]:
    """What the history keeps of these days for Wrapped: numbers only."""
    ordinals = sorted(ordinals)
    if not ordinals:
        return {}
    said = _by_day(talk.read(date.fromordinal(ordinals[0])), _sent(teams.load()), set(report.clis))
    out = {}
    for ordinal in ordinals:
        spans = wrapped.work_spans(report.by_day.get(ordinal, ()))
        many, at = _at_once(spans)
        out[ordinal] = said.get(ordinal, dict.fromkeys(SAID, 0)) | {
            "at_once": many, "at": round(at or 0), "longest": round(_longest(spans)[0]),
            "files": len({path for event in report.by_day.get(ordinal, ()) for path in event.files})}
    return out


def keep(report: Report) -> bool:
    """Adds them to the finished days of a count that the history has without them, where the files still tell the whole
    day. Reads the transcripts of those days (some 10 s for a busy one, once): off the window's thread, when there is
    time. True when it added any."""
    kept, totals = history.load(), {report.first.toordinal() + k: use.total for k, use in enumerate(report.daily())}
    bare = [day for day, one in kept.items() if one.said is None and one.source == "tabmancer" and day not in report.archive
            and totals.get(day) == one.use.total]
    if bare:
        history.keep_said(of_days(report, bare))
    return bool(bare)


def _sent(saved: Mapping[str, teams.Team]) -> list[tuple[int, str, str]]:
    """The messages of the teams' own bus: (day, sender, receiver) by session name. Those that went by Claude Code's own
    messages are in the transcripts (talk.py)."""
    out = []
    for team in saved.values():
        members = {member.name for member in team.members}
        for row in teambus.messages(team.name):
            if row["from"] in members and row["to"] in members and row["from"] != row["to"]:
                out.append((row["at"].toordinal(), f"{team.name}-{row['from']}", f"{team.name}-{row['to']}"))
    return out


def _by_day(said: Mapping[str, Mapping[int, talk.Talk]], sent: Iterable[tuple[int, str, str]], among: set[str]) -> dict[int, dict[str, int]]:
    whole: dict[int, talk.Talk] = defaultdict(talk.Talk)
    for sid, days in said.items():
        if sid in among:
            for day, one in days.items():
                whole[day].add(one)
    bus = Counter(day for day, _, _ in sent)
    return {day: {"yours": whole[day].yours, "your_words": whole[day].your_words, "their_words": whole[day].their_words,
                  "questions": whole[day].questions, "between": sum(whole[day].heard.values()) + bus[day]}
            for day in {*whole, *bus}}


def _at_once(spans: Mapping[str, list[list[float]]]) -> tuple[int, float | None]:
    """The most sessions at work at one time, and when: the longest of those times."""
    edges = sorted((at, step) for own in spans.values() for begin, end in own for at, step in ((begin, 1), (end, -1)))
    now = most = 0
    long, when = 0.0, None
    for k, (at, step) in enumerate(edges):
        now += step
        if step > 0 and now >= most:
            lasts = edges[k + 1][0] - at
            if now > most or lasts > long:
                most, long, when = now, lasts, at
    return most, when


def _longest(spans: Mapping[str, list[list[float]]]) -> tuple[float, str]:
    """The longest one session was at work without a break, and which."""
    return max(((end - begin, sid) for sid, own in spans.items() for begin, end in own), default=(0.0, ""))


# --- the story ------------------------------------------------------------------------------------------------

def _window(report: Report, first: date, days: int) -> Report:
    """A count of these days alone."""
    a, b = first.toordinal(), first.toordinal() + days
    begin = datetime.combine(first, datetime.min.time()).timestamp()
    end = datetime.combine(first + timedelta(days=days), datetime.min.time()).timestamp()
    low = bisect.bisect_left(report.events, begin, key=lambda e: e.at)
    high = bisect.bisect_left(report.events, end, key=lambda e: e.at)
    return Report(first, days, {cell: use for cell, use in report.cells.items() if a <= cell[1] < b},
                  folders=report.folders, clis=report.clis, events=report.events[low:high],
                  archive={day: kept for day, kept in report.archive.items() if a <= day < b})


def tell(report: Report, sessions: Mapping[str, Session], last: date, period: str = WEEK, *,
         saved: dict[str, teams.Team] | None = None, said: Mapping[str, Mapping[int, talk.Talk]] | None = None,
         opened: list[dict] | None = None, shut: list[datetime] | None = None, hues: Hues = plain_hues,
         album: tuple[Past, ...] = (), names: bool = False) -> Story:
    """The period that ended on `last`. report: a count (history.collect) from its first day on at least; the period before
    is told where that is in it too. sessions: as many as are known (find_sessions). The rest, when not given, is read:
    the teams, what was said (talk.read), the sessions opened again, the computer's restarts. hues: the colours Space
    has (desktop.shows.hues). Nothing here is the window's: call it from any thread."""
    span = SPAN[period]
    first = last - timedelta(days=span - 1)
    saved = teams.load() if saved is None else saved
    said = talk.read(first) if said is None else said
    opened = wrapped.opened_sessions() if opened is None else opened
    now = _window(report, first, span)
    use = teamstats.period(now, dict(sessions), saved)
    crew_tints, tints = hues(use)
    size = 7 if period == MONTH else 1  # the days of a step
    each = span // size  # the steps
    days = range(first.toordinal(), first.toordinal() + span)

    calls: dict[str, list[int]] = defaultdict(lambda: [0] * each)
    day_calls = [0] * span
    for ordinal, events in now.by_day.items():
        k = ordinal - days[0]
        for event in events:
            if event.tools and 0 <= k < span:
                calls[event.session][k // size] += len(event.tools)
                day_calls[k] += len(event.tools)
    for ordinal, kept in now.archive.items():
        day_calls[ordinal - days[0]] += sum(kept.tools.values()) + kept.calls
    steps = _steps(use, first, size, each, day_calls, tints)

    spans = wrapped.work_spans(now.events)
    many, when = _at_once(spans)
    longest, who = _longest(spans)
    kept_said = [kept.said for kept in now.archive.values() if kept.said]
    for one in kept_said:  # a day whose files are gone, or some of them
        if one.get("at_once", 0) > many:
            many, when = one["at_once"], one.get("at") or None
        if one.get("longest", 0) > longest:
            longest, who = float(one["longest"]), ""

    dark = sum(kept.use.total for kept in now.archive.values() if kept.said is None) > use.total.total * LITTLE
    if dark:  # what the few files left tell is not the period's
        many, when, longest, who = 0, None, 0.0, ""
    timeless = sum(kept.use.total for kept in now.archive.values() if kept.source == "claude") > use.total.total * LITTLE

    sent = [row for row in _sent(saved) if row[0] in days]
    talked, pair = _talked(now, use, sessions, said, sent, days)
    if dark:
        talked, pair = dict.fromkeys(SAID), None
    back, back_at, restart = _back(now, opened, shut, first, span)
    faces, crews, place = _cast(use, calls, size, each, crew_tints, tints, back, {who, *(pair[:2] if pair else ())})
    before_first = first - timedelta(days=span)
    before = report.between(before_first, first - timedelta(days=1)).total if report.first <= before_first else 0
    seconds = 0.0 if timeless else sum(use.day_seconds)
    count = len(use.sessions) + max((kept.sessions for kept in now.archive.values()), default=0)
    story = Story(
        period, steps, faces, crews, count, use.total.total, seconds, sum(day_calls), before or None, many,
        datetime.fromtimestamp(when) if when and many else None, longest, place.get(who), talked["between"],
        (place[pair[0]], place[pair[1]], pair[2]) if pair else None, talked["yours"], talked["your_words"],
        talked["their_words"], talked["questions"], len(back), back_at, restart, album=album,
        number=album[-1].number + 1 if album else 1, names=names)
    title, why = titled(story, _Hours.of(now, use, dark, timeless))
    return replace(story, title=title, why=why)


def _steps(use: PeriodUse, first: date, size: int, each: int, calls: list[int], tints: Mapping[str, str]) -> tuple[Step, ...]:
    out = []
    for k in range(each):
        days = range(k * size, (k + 1) * size)
        parts: Counter[str] = Counter()
        for lane in use.project_lanes:
            much = sum(lane.days.get(day, 0) for day in days)
            if much:
                parts[_tint(tints, lane.key)] += much
        whole = sum(parts.values())
        ids = {sid for sid, one in use.sessions.items() if any(day in one.days for day in days)}
        gone = max((kept.sessions for day in days if (kept := use.archive.get(first.toordinal() + day))), default=0)
        out.append(Step(first + timedelta(days=days[0]), first + timedelta(days=days[-1]), sum(use.daily[day] for day in days),
                        sum(use.day_seconds[day] for day in days), sum(calls[day] for day in days), len(ids) + gone,
                        tuple((tint, much / whole) for tint, much in parts.most_common())))
    return tuple(out)


def _tint(tints: Mapping[str, str], key: str) -> str:
    return tints.get(key) or PLAIN[sum(key.encode("utf-8", "replace")) % len(PLAIN)]


def _cast(use: PeriodUse, calls: Mapping[str, list[int]], size: int, each: int, crew_tints: Mapping[str, str],
          tints: Mapping[str, str], back: set[str], needed: set[str]
          ) -> tuple[tuple[Face, ...], tuple[Crew, ...], dict[str, int]]:
    """The faces, the crews and where each session is among the faces. A member that took several sessions one after the
    other has a face for each; in its crew it is there once, as the one that did most."""
    order = sorted(use.sessions.values(), key=lambda one: -one.use.total)
    chosen = order[:MOST]
    small = [one for one in order[MOST:] if one.id in needed | back]  # whoever a fact is told of is there, if there is room
    extra = sorted(small, key=lambda one: one.id not in needed)[:MOST // 2]
    chosen = chosen[:MOST - len(extra)] + extra
    place = {one.id: k for k, one in enumerate(chosen)}
    crews, crew_of, leads = [], {}, set()
    for team in use.teams:
        seats = [(member, [place[sid] for sid in member.ids if sid in place]) for member in team.members]
        seats = [(member, at) for member, at in seats if at]
        if not seats:
            continue
        for member, at in seats:
            for k in at:
                crew_of[k] = len(crews)
                if member.lead:
                    leads.add(k)
        crews.append(Crew(team.name, _tint(crew_tints, team.name), tuple(min(at) for _, at in seats)))
    faces = []
    for k, one in enumerate(chosen):
        crew = crew_of.get(k)
        tokens = [0] * each
        for day, much in one.days.items():
            tokens[day // size] += much
        whose = one.id if crew is None else f"{crews[crew].name}/{one.member}"  # its face, as everywhere (facemarks)
        tint = _tint(tints, folder_key(one.folder)) if crew is None else crews[crew].tint
        faces.append(Face(whose, one.cli, tint, k in leads, crew, one.project if crew is None else one.member,
                          tuple(tokens), tuple(calls.get(one.id, [0] * each)),
                          one.seconds, one.id in back))
    return tuple(faces), tuple(crews), place


def _talked(now: Report, use: PeriodUse, sessions: Mapping[str, Session], said: Mapping[str, Mapping[int, talk.Talk]],
            sent: list[tuple[int, str, str]], days: range) -> tuple[dict[str, int | None], tuple[str, str, int] | None]:
    """The numbers of what was said, each day's the larger of what the files tell and what was kept; and the two sessions
    that talked most."""
    counted = _by_day({sid: own for sid, own in said.items() if sid in now.clis}, sent, set(now.clis))
    out: dict[str, int | None] = dict.fromkeys(SAID, 0)
    for day in days:
        kept = now.archive.get(day)
        here = counted.get(day, {})
        if kept is not None and not kept.part and kept.said is None and not here and kept.use.total:
            return dict.fromkeys(SAID), None  # a day nobody kept this of: its sum would be too small
        for name in SAID:
            out[name] += max(here.get(name, 0), (kept.said or {}).get(name, 0) if kept is not None else 0)
    called = {sid: teamstats.called(sessions[sid]) for sid in use.sessions if sid in sessions}
    by_name: dict[str, str] = {}
    for sid in sorted(called, key=lambda sid: use.sessions[sid].use.total):  # of one name, who did most
        by_name[called[sid]] = sid
    two: Counter[tuple[str, str]] = Counter()
    for sid, own in said.items():
        if sid in called:
            for day, one in own.items():
                if day in days:
                    for sender, many in one.heard.items():
                        two[tuple(sorted((sender, called[sid])))] += many
    for _, sender, receiver in sent:
        two[tuple(sorted((sender, receiver)))] += 1
    for (a, b), many in two.most_common():
        if a != b and a in by_name and b in by_name:
            return out, (by_name[a], by_name[b], many)
    return out, None


def _back(now: Report, opened: list[dict], shut: list[datetime] | None, first: date, span: int
          ) -> tuple[set[str], datetime | None, bool]:
    """The sessions tabmancer opened again, when the most of them came back, and whether the computer had gone down
    between their last work and that: then it is those that came back at that time, and no others."""
    begin, end = (datetime.combine(first + timedelta(days=d), datetime.min.time()).timestamp() for d in (0, span))
    ours = sorted((float(e["at"]), str(e.get("session"))) for e in opened if e.get("how") in ("resume", "auto")
                  and isinstance(e.get("at"), (int, float)) and begin <= e["at"] < end)
    if not ours:
        return set(), None, False
    downs = sorted(moment.timestamp() for moment in (shutdowns.recent_shutdowns() if shut is None else shut))
    worked: dict[str, list[int]] = defaultdict(list)
    for event in now.events:
        worked[event.session].append(event.at)

    def fell(sid: str, at: float) -> bool:
        times = worked.get(sid, [])
        k = bisect.bisect_left(times, at)
        since = times[k - 1] - 60 if k else at - 86400
        return any(since <= down < at for down in downs)

    groups: list[tuple[int, int, float, set[str]]] = []  # how many after a restart, how many, when, who
    for at, _ in ours:
        ids = {sid for when, sid in ours if at <= when <= at + APART}
        after = {sid for sid in ids if fell(sid, at)}
        groups.append((len(after) if len(after) > 1 else 0, len(ids), -at, after if len(after) > 1 else ids))
    many, _, at, ids = max(groups, key=lambda group: group[:3])
    return (ids if many else {sid for _, sid in ours}), datetime.fromtimestamp(-at), many > 0


# --- its title -------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Hours:
    """What a title may go by besides the story itself."""

    night: float = 0.0  # shares of the time at work
    early: float = 0.0
    weekend: float = 0.0
    timed: float = 0.0  # seconds that have an hour
    files: int | None = 0  # edited; None: not known for all of it

    @classmethod
    def of(cls, now: Report, use: PeriodUse, dark: bool, timeless: bool) -> _Hours:
        hours, weekend = [0.0] * 24, 0.0
        for k, day in enumerate(use.by_day):
            hours = [a + b for a, b in zip(hours, day.work, strict=True)]
            if use.date(k).weekday() >= 5:
                weekend += sum(day.work)
        whole, files = sum(hours), len({path for event in now.events for path in event.files})
        share = (lambda those: sum(hours[h] for h in those) / whole) if whole else (lambda _: 0.0)
        return cls(share(NIGHT), share(EARLY), weekend / whole if whole else 0.0,
                   0.0 if timeless else whole,
                   None if dark else files or (None if any((kept.said or {}).get("files") for kept in now.archive.values()) else 0))


TITLES = ("The Comeback Kid", "The Conductor", "The Go-Between", "The Marathoner", "The Night Owl", "The Early Bird",
          "The Weekend Warrior", "The Record Breaker", "The Regular", "The Quiet One", "The Builder", "The Explorer")


def _s(count: int, what: str) -> str:
    return f"{count:,} {what}{'' if count == 1 else 's'}"


def titled(story: Story, hours: _Hours) -> tuple[str, str]:
    """The title a period earned and the fact it did it with. Each is measured against what it takes; one that was given
    in one of the last three weeks has to have earned it by more, so that not every week of a busy user is the same."""
    weeks = len(story.steps) if story.period == MONTH else 1
    usual = sorted(past.tokens for past in story.album if past.tokens)
    middle = usual[len(usual) // 2] * weeks if len(usual) >= 3 else 0
    if not story.sessions and not story.tokens:
        return "The Quiet One", "No session at all, and that is fine"
    if story.sessions <= 2 * weeks:
        return "The Quiet One", f"{_s(story.sessions, 'session')}, and room for more"
    if story.tokens < middle * 0.2:
        return "The Quiet One", f"{human(story.tokens)} tokens, a fifth of a usual {story.period} or less"
    timed = hours.timed >= 2 * 3600 * weeks  # shares of little time say little
    worked = sum(1 for step in story.steps if step.tokens)
    pct = lambda share: f"{round(share * 100)}% of the work"
    after = "came back after a restart" if story.restart else "were opened again"
    found = [
        (story.back / (3 * weeks), "The Comeback Kid", f"{_s(story.back, 'session')} {after}"),
        (story.at_once / 5, "The Conductor", f"{story.at_once} sessions at work at once"),
        ((story.between or 0) / (150 * weeks), "The Go-Between", f"{_s(story.between or 0, 'message')} between sessions"),
        (story.longest / (3 * 3600), "The Marathoner", f"One session at work for {clock(story.longest)} without a long pause"),
        (hours.night / 0.3 if timed else 0, "The Night Owl", f"{pct(hours.night)} after ten at night"),
        (hours.early / 0.25 if timed else 0, "The Early Bird", f"{pct(hours.early)} before nine"),
        (hours.weekend / 0.4 if timed else 0, "The Weekend Warrior", f"{pct(hours.weekend)} at the weekend"),
        (1.5 if story.period == WEEK and len(usual) >= 3 and story.tokens > usual[-1] else 0, "The Record Breaker",
         f"{human(story.tokens)} tokens, more than any week before"),
        (1.0 if story.period == WEEK and worked == 7 else 0, "The Regular", "At work on all seven days"),
    ]
    had = [past.title for past in story.album[-3:]] if story.period == WEEK else []  # a month may be called as its weeks
    earned = [(min(score, 3.0) / (1 + 2 * had.count(title)), title, why) for score, title, why in found]
    score, title, why = max(earned, key=lambda one: one[0])
    if score >= 1:
        return title, why
    if hours.files:
        return "The Builder", f"{_s(hours.files, 'file')} edited"
    if hours.files == 0 and story.seconds:
        return "The Explorer", f"{_s(story.sessions, 'session')}, not one file changed"
    best = story.steps[story.best]
    return "The Builder", f"{human(best.tokens)} tokens on {DAYS[best.first.weekday()]} alone" if story.period == WEEK else \
        f"{human(story.tokens)} tokens in four weeks"


# --- the album ---------------------------------------------------------------------------------------------------

def past(story: Story) -> Past:
    """A week as the album keeps it."""
    tint = next((tint for tint, _ in story.steps[story.best].parts), PLAIN[0])
    much: Counter[str] = Counter()
    for step in story.steps:
        for colour, share in step.parts:
            much[colour] += share * step.tokens
    seats = [k for crew in story.crews for k in crew.faces]
    seats += [k for k, face in enumerate(story.cast) if k not in seats and face.crew is None]
    most = sorted(seats, key=lambda k: -story.cast[k].tokens)
    row = {id(face) for face in varied(tuple(story.cast[k] for k in most), 6)}  # not six of one large team
    seats = [k for k in seats if id(story.cast[k]) in row]
    return Past(story.last, story.number, story.title, story.why, much.most_common(1)[0][0] if much else tint, story.tokens,
                story.seconds, story.at_once, story.between, story.longest,
                tuple((story.cast[k].cli, story.cast[k].tint, story.cast[k].lead) for k in seats))


def _row(one: Past) -> dict:
    return {"last": one.last.isoformat(), "number": one.number, "title": one.title, "why": one.why, "tint": one.tint,
            "tokens": one.tokens, "seconds": round(one.seconds), "at_once": one.at_once, "between": one.between,
            "longest": round(one.longest), "faces": [list(face) for face in one.faces]}


def _past(row: object) -> Past | None:
    try:
        if not all(math.isfinite(row[name]) for name in ("number", "tokens", "seconds", "at_once", "longest")):
            return None
        return Past(date.fromisoformat(row["last"]), int(row["number"]), str(row["title"]), str(row["why"]), str(row["tint"]),
                    int(row["tokens"]), float(row["seconds"]), int(row["at_once"]),
                    None if row["between"] is None else int(row["between"]), float(row["longest"]),
                    tuple((str(cli), str(tint), bool(lead)) for cli, tint, lead in row["faces"]))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def album() -> tuple[Past, ...]:
    """The weeks told, the newest last."""
    return _album() or ()


def _album() -> tuple[Past, ...] | None:
    """The same; None where it is there but could not be read, or is a newer tabmancer's: not to be written over."""
    saved = kept_json(ALBUM, aside=True)
    if saved is None or isinstance(saved.get("format"), int) and saved["format"] > FORMAT:
        return None
    rows = saved.get("weeks") if saved.get("format") == FORMAT else None
    found = [one for row in (rows if isinstance(rows, list) else []) if (one := _past(row)) is not None]
    return tuple(sorted(found, key=lambda one: one.last))


def _keep(weeks: Iterable[Past]) -> None:
    try:
        write_json(ALBUM, {"format": FORMAT, "weeks": [_row(one) for one in weeks]}, indent=None)
    except OSError:
        pass  # told all the same; tried again the next time


# --- all of it ---------------------------------------------------------------------------------------------------

def told(last: date, period: str = WEEK, *, hues: Hues = plain_hues, names: bool = False,
         today: date | None = None) -> Story:
    """The period that ended on `last`, from the files, its week kept in the album. The first time, the weeks before it are
    filled in as far as they are known, so it takes longer (some 30 s for 13 GB of transcripts, then 3 s)."""
    today = today or date.today()
    there = _album()
    known = {one.last: one for one in there or ()}
    if not known and history.first_day() is None:
        history.collect(90)  # nothing was counted before: this keeps the days it finds finished
    start = history.first_day() or last
    ends = [last - timedelta(days=7 * k) for k in range(min(OLDEST, (last - start).days // 7 + 1))][::-1]
    span = SPAN[period]
    ahead = [known[end] for end in sorted(known) if end > last]  # told while the clock was ahead: kept, and not gone by
    known = {end: one for end, one in known.items() if end <= last}
    missing = [end for end in ends if not known or end > max(known)]
    since = min([*(end - timedelta(days=6) for end in missing), last - timedelta(days=2 * span - 1)])
    report = history.collect((today - since).days + 1)
    keep(report)
    sessions = {s.session_id: s for s in find_sessions(report.days, include_all=True, quick=True)}
    held = min((e.at for e in report.events), default=0.0)
    said = talk.read(max(since, date.fromtimestamp(held))) if held else {}
    given = {"saved": teams.load(), "said": said, "opened": wrapped.opened_sessions(), "shut": shutdowns.recent_shutdowns(),
             "hues": hues}
    weeks = [known[end] for end in sorted(known)]
    story = None  # the week itself, when it is told for the first time
    for end in missing:
        one = tell(report, sessions, end, WEEK, album=tuple(weeks), **given)
        if one.tokens:
            weeks.append(past(one))
            story = one if end == last else story
    if missing and there is not None:
        _keep([*weeks, *ahead])
    before = tuple(one for one in weeks if one.last < last or period == MONTH and one.last == last)  # a month has its own
    if period == WEEK and story is not None:
        return replace(story, names=names)
    out = tell(report, sessions, last, period, album=before, names=names, **given)
    here = next((one for one in weeks if one.last == last), None)
    if here is None:
        return out
    # Told again, a week is the one it was: its number and its title as the album has them.
    return replace(out, number=here.number) if period == MONTH else replace(out, number=here.number, title=here.title, why=here.why)
