"""Whose work a count was, and when: a period's tokens, time and sessions by team, member, day and hour, what you
did outside any team, and what cannot be told. No UI: the window's stats draw it (desktop/statstimeline.py, the
first page, and desktop/statsspace.py, the Teams tab).

    use = teamstats.period(report, sessions)   # off the window's thread: it goes through every reply

A session is a team's by what tabmancer named it: a saved team's member (teams.member_of), one that left it
since, or, for a team you have removed, by its name, <team>-<member>, beside a <team>-lead in the same folder.
A day whose session files are gone is told by the history (history.py): with its teams and hours when it was kept
by this version or a later one, else as `nameless`: tokens only.

Hours are counted from the first midnight of the period (day * 24 + hour of the day), days from 0."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from . import stats, teams
from .agy import TEAM_TAG
from .sessions import Session, folder_key
from .tokens import Report, Tokens, human

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)+")  # as tabmancer names a member's session
LEAD = "lead"
UNLISTED = "(not in the session list)"


# --- what a period was -------------------------------------------------------------------------------

@dataclass
class SessionUse:
    """One session's share of the period."""

    id: str
    title: str
    project: str  # its folder's name
    folder: str
    cli: str = "claude"
    model: str = ""  # the one most of its tokens went to
    use: Tokens = field(default_factory=Tokens)
    seconds: float = 0.0  # time at work
    days: dict[int, int] = field(default_factory=dict)  # day -> tokens
    hours: dict[int, int] = field(default_factory=dict)  # hour of the period -> tokens
    team: str = ""  # TeamUse.key; "" outside teams
    member: str = ""
    known: bool = True  # False: not in any list any more, so it has no title and cannot be opened


@dataclass
class MemberUse:
    name: str
    lead: bool = False
    cli: str = "claude"
    model: str = ""
    left: bool = False  # not in the team any more
    use: Tokens = field(default_factory=Tokens)
    seconds: float = 0.0
    sessions: int = 0  # the kept days' too, which have no ids
    ids: list[str] = field(default_factory=list)  # into PeriodUse.sessions, most tokens first
    days: dict[int, int] = field(default_factory=dict)
    hours: dict[int, int] = field(default_factory=dict)


@dataclass
class TeamUse:
    key: str  # tells two teams of one name in two folders apart
    name: str
    folder: str
    saved: bool = True  # False: removed since, known by its sessions' names
    members: list[MemberUse] = field(default_factory=list)  # the lead first, then most tokens first
    use: Tokens = field(default_factory=Tokens)
    seconds: float = 0.0  # its members side by side counted once
    days: dict[int, int] = field(default_factory=dict)
    hours: dict[int, int] = field(default_factory=dict)

    @property
    def sessions(self) -> int:
        return sum(m.sessions for m in self.members)

    @property
    def first(self) -> int:
        """Its first day of work in the period."""
        return min(self.days, default=0)

    @property
    def last(self) -> int:
        return max(self.days, default=0)


@dataclass
class PeriodUse:
    """The period. teams + alone + unknown + nameless = total."""

    first: date
    days: int
    whole: bool = False  # all time
    now: int = 0  # the hour of the period it was counted in: nothing is after it
    total: Tokens = field(default_factory=Tokens)
    daily: list[int] = field(default_factory=list)  # tokens on each day, all of them
    day_seconds: list[float] = field(default_factory=list)  # time at work, side by side counted once
    day_sessions: list[int] = field(default_factory=list)
    session_count: int = 0
    session_seconds: float = 0.0  # a session's, on average
    teams: list[TeamUse] = field(default_factory=list)  # most tokens first
    sessions: dict[str, SessionUse] = field(default_factory=dict)
    alone: MemberUse = field(default_factory=lambda: MemberUse(""))  # what no team did, as one
    unknown: MemberUse = field(default_factory=lambda: MemberUse(""))  # sessions with no name left to tell by
    nameless: dict[int, int] = field(default_factory=dict)  # day -> tokens, where only the day's sum was kept
    projects: list[tuple[str, str, Tokens]] = field(default_factory=list)  # (folder key, name, use), most first
    models: list[tuple[str, int]] = field(default_factory=list)  # (full name, tokens)
    clis: list[tuple[str, int]] = field(default_factory=list)  # (key, tokens), the kept days left out
    tools: list[tuple[str, int]] = field(default_factory=list)  # (name, calls)
    records: list[tuple[str, str, str]] = field(default_factory=list)  # (what, how much, when or which)
    before: stats.Before | None = None  # the period before it, as long

    @property
    def seconds(self) -> float:
        return sum(self.day_seconds)

    @property
    def active_days(self) -> int:
        return sum(1 for s, n in zip(self.day_seconds, self.daily, strict=True) if s > 0 or n)

    @property
    def in_teams(self) -> int:
        return sum(team.use.total for team in self.teams)

    @property
    def named_from(self) -> date | None:
        """Since when teams and hours are known; None: for all of it."""
        return self.date(max(self.nameless) + 1) if self.nameless else None

    def date(self, day: int) -> date:
        return self.first + timedelta(days=day)

    def team(self, key: str) -> TeamUse | None:
        return next((t for t in self.teams if t.key == key), None)

    def against(self) -> dict[str, str]:
        """tokens, seconds, sessions, projects -> how it stands to the period before ("▲ 23%"); empty when
        there is nothing to compare or too little of it."""
        then = self.before
        if then is None or not then.tokens.total or self.total.total > then.tokens.total * LITTLE:
            return {}
        out = {"tokens": against(self.total.total, then.tokens.total), "sessions": against(self.session_count, then.sessions)}
        if then.timed:  # Claude Code's own record keeps neither time nor projects
            out["seconds"] = against(self.seconds, then.seconds)
            out["projects"] = against(len(self.projects), sum(1 for v in then.projects.values() if v))
        return {what: said for what, said in out.items() if said}


# --- counted ------------------------------------------------------------------------------------------

def period(report: Report, sessions: dict[str, Session], saved: dict[str, teams.Team] | None = None,
           before: stats.Before | None = None) -> PeriodUse:
    """The count (all of it or one project's: stats.only) by team, member, day and hour. `sessions`: as many as
    are known, not only the list's days: one not among them is `unknown`. `saved`: teams.load() when not given."""
    saved = teams.load() if saved is None else saved
    first = report.first.toordinal()
    activity = report.activity
    lengths = [s for s in activity.session_seconds.values() if s > 0]
    models: Counter[str] = Counter({m: u.total for m, u in report.models.items()})
    out = PeriodUse(
        report.first, report.days, report.whole, now=(report.days - 1) * 24 + datetime.now().hour, total=report.total(),
        daily=[use.total for use in report.daily()], day_seconds=list(activity.day_seconds),
        day_sessions=list(activity.sessions_per_day), session_count=stats.session_count(report),
        session_seconds=sum(lengths) / len(lengths) if lengths else 0.0,
        projects=[(folder_key(row["folder"]), row["project"], row["tokens"]) for row in stats.per_project(report, sessions)],
        models=models.most_common(), clis=[(row["cli"], row["tokens"].total) for row in stats.per_cli(report)],
        tools=stats.tools(report, tagged=len(set(report.clis.values())) > 1), records=stats.records(report, sessions),
        before=before)
    out.sessions = _sessions(report, sessions)
    placed = _placed({sid: sessions[sid] for sid in out.sessions if sid in sessions}, saved)
    found: dict[str, TeamUse] = {}
    of_team: dict[str, set[str]] = defaultdict(set)
    of_member: dict[tuple[str, str], set[str]] = defaultdict(set)
    for one in sorted(out.sessions.values(), key=lambda s: -s.use.total):
        at = placed.get(one.id)
        if at is None:
            _more(out.alone if one.known else out.unknown, one)
            continue
        team = _team(found, at.team, at.folder, at.saved)
        member = _member(team, at.member, saved, one.cli, at.left)
        one.team, one.member = team.key, member.name
        _more(member, one)
        of_team[team.key].add(one.id)
        of_member[team.key, member.name].add(one.id)
    walls = report.wall_seconds_by(dict(of_team))
    apart = report.wall_seconds_by(dict(of_member))
    for (key, name), seconds in apart.items():
        next(m for m in found[key].members if m.name == name).seconds = seconds
    for key, seconds in walls.items():
        found[key].seconds = seconds
    model_of: dict[int, Counter[str]] = defaultdict(Counter)
    for team in found.values():
        for member in team.members:
            for sid in member.ids:
                model_of[id(member)][out.sessions[sid].model] += out.sessions[sid].use.total
    for ordinal, day in report.archive.items():
        at_day = ordinal - first
        if not 0 <= at_day < report.days:
            continue
        if day.teams is None:
            if day.use.total:
                out.nameless[at_day] = day.use.total
            continue
        left = day.use.total
        for row in day.teams["rows"]:
            use = Tokens(*row["use"])
            left -= use.total
            if row["team"]:
                still = row["team"] in saved and folder_key(saved[row["team"]].cwd) == folder_key(row["at"])
                team = _team(found, row["team"], row["at"], still)
                member = _member(team, row["member"], saved, row["cli"])
                model_of[id(member)][row["model"]] += use.total
            else:
                member = out.alone
            member.use.add(use)
            member.seconds += row["seconds"]
            member.sessions += row["sessions"]
            member.days[at_day] = member.days.get(at_day, 0) + use.total
            for hour, count in row["hours"].items():
                hour = at_day * 24 + int(hour)
                member.hours[hour] = member.hours.get(hour, 0) + count
        for row in day.teams["walls"]:
            team = found.get(_key(row["team"], row["at"]))
            if team is not None:
                team.seconds += row["seconds"]
        if left > 0:  # sessions it had no name for
            out.unknown.use.add(Tokens(unsplit=left))
            out.unknown.days[at_day] = out.unknown.days.get(at_day, 0) + left
    for team in found.values():
        for member in team.members:
            member.model = max(model_of[id(member)], key=model_of[id(member)].__getitem__, default="")
            team.use.add(member.use)
            for mine, theirs in ((team.days, member.days), (team.hours, member.hours)):
                for at_, count in theirs.items():
                    mine[at_] = mine.get(at_, 0) + count
        team.members.sort(key=lambda m: (not m.lead, -m.use.total))
    out.teams = sorted(found.values(), key=lambda t: -t.use.total)
    return out


def kept(report: Report, ordinals: Iterable[int], sessions: dict[str, Session],
         saved: dict[str, teams.Team] | None = None) -> dict[int, dict]:
    """What the history keeps of these days (Day.teams): a row for each member's work that day and one a project
    for what no team did, with its hours; the time at work of each team. Plain JSON."""
    saved = teams.load() if saved is None else saved
    placed = _placed({sid: s for sid, s in sessions.items() if sid in report.folders or sid in report.clis}, saved)
    out: dict[int, dict] = {}
    for ordinal in ordinals:
        one = Report(date.fromordinal(ordinal), 1, folders=report.folders, clis=report.clis,
                     cells={cell: use for cell, use in report.cells.items() if cell[1] == ordinal})
        end = datetime.combine(one.first + timedelta(days=1), datetime.min.time()).timestamp()
        one.events = [e for e in report.events if one.start <= e.at < end]
        rows: dict[tuple, dict] = {}
        ids: dict[tuple, set[str]] = defaultdict(set)
        walls: dict[tuple[str, str], set[str]] = defaultdict(set)
        for use in _sessions(one, sessions).values():
            if not use.known:
                continue
            at = placed.get(use.id)
            key = (at.team, folder_key(at.folder), at.member) if at else ("", "", folder_key(use.folder))
            row = rows.setdefault(key, {
                "team": at.team if at else "", "at": at.folder if at else "", "member": at.member if at else "",
                "cli": use.cli, "model": use.model, "folder": use.folder, "use": [0] * 5, "seconds": 0, "sessions": 0,
                "hours": {}})
            row["use"] = [a + b for a, b in zip(row["use"], (use.use.input, use.use.cache_write, use.use.cache_read,
                                                             use.use.output, use.use.unsplit), strict=True)]
            row["sessions"] += 1
            for hour, count in use.hours.items():
                row["hours"][str(hour)] = row["hours"].get(str(hour), 0) + count
            ids[key].add(use.id)
            if at:
                walls[at.team, at.folder].add(use.id)
        for key, seconds in one.wall_seconds_by(dict(ids)).items():
            rows[key]["seconds"] = round(seconds)
        out[ordinal] = {"rows": list(rows.values()), "walls": [
            {"team": team, "at": folder, "seconds": round(seconds)}
            for (team, folder), seconds in one.wall_seconds_by(dict(walls)).items()]}
    return out


# --- how ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _At:
    team: str
    folder: str
    member: str
    saved: bool = True
    left: bool = False


def _key(team: str, folder: str) -> str:
    return f"{team}|{folder_key(folder)}"


def _team(found: dict[str, TeamUse], name: str, folder: str, saved: bool) -> TeamUse:
    key = _key(name, folder)
    team = found.setdefault(key, TeamUse(key, name, folder, saved))
    team.saved = team.saved or saved
    return team


def _member(team: TeamUse, name: str, saved: dict[str, teams.Team], cli: str, left: bool = False) -> MemberUse:
    for member in team.members:
        if member.name == name:
            return member
    plays = next((m for m in saved[team.name].members if m.name == name), None) if team.saved and team.name in saved else None
    member = MemberUse(name, plays.lead if plays else name == LEAD, cli, left=left or team.saved and plays is None)
    team.members.append(member)
    return member


def _more(member: MemberUse, one: SessionUse) -> None:
    member.use.add(one.use)
    member.seconds += one.seconds
    member.sessions += 1
    member.ids.append(one.id)
    for mine, theirs in ((member.days, one.days), (member.hours, one.hours)):
        for at, count in theirs.items():
            mine[at] = mine.get(at, 0) + count


def _sessions(report: Report, sessions: dict[str, Session]) -> dict[str, SessionUse]:
    first = report.first.toordinal()
    out: dict[str, SessionUse] = {}
    for (sid, ordinal), use in report.cells.items():
        day = ordinal - first
        if not 0 <= day < report.days:
            continue
        one = out.get(sid)
        if one is None:
            known = sessions.get(sid)
            folder = stats.folder_of(sid, report, sessions)
            one = out[sid] = SessionUse(sid, (known.title or known.first_prompt or sid[:8]) if known else UNLISTED,
                                        stats.project_name(folder), folder, stats.cli_of(sid, report),
                                        seconds=report.activity.session_seconds.get(sid, 0.0), known=known is not None)
        one.use.add(use)
        one.days[day] = one.days.get(day, 0) + use.total
    models: dict[str, Counter[str]] = defaultdict(Counter)
    quarter: dict[int, int] = {}  # a quarter of an hour since the epoch -> the hour of the period (the clock's, so
    for event in report.window_events():  # a day the clocks change has its hours where the clock had them)
        one = out.get(event.session)
        count = event.use.total
        if one is None or not count:
            continue
        slot = event.at // 900
        hour = quarter.get(slot)
        if hour is None:
            when = datetime.fromtimestamp(event.at)
            hour = quarter[slot] = (when.toordinal() - first) * 24 + when.hour
        one.hours[hour] = one.hours.get(hour, 0) + count
        models[event.session][event.model] += count
    for sid, counts in models.items():
        out[sid].model = max(counts, key=counts.__getitem__)
    return out


def called(session: Session) -> str:
    """The name tabmancer started a session under: its title, or the tag of its first prompt (Antigravity's
    and Codex's have no title of their own)."""
    tag = TEAM_TAG.search((session.first_prompt or "")[:400]) if session.cli != "claude" else None
    return (tag.group(1) if tag else session.title or "").lower()


def _placed(sessions: dict[str, Session], saved: dict[str, teams.Team]) -> dict[str, _At]:
    """session id -> whose it was, for each one that was a team's."""
    out: dict[str, _At] = {}
    named: list[tuple[Session, str, _At | None]] = []  # the session, its name, the saved team it fits as one that left
    longest = sorted(saved.values(), key=lambda t: -len(t.name))
    for sid, session in sessions.items():
        found = teams.member_of(session, saved)
        if found is not None:
            out[sid] = _At(found[0].name, found[0].cwd, found[1].name)
            continue
        name = called(session)
        if not NAME.fullmatch(name):
            continue
        was = next((t for t in longest if name.startswith(t.name + "-") and teams.in_team_folder(t, session.cwd)
                    and teams.since_made(t, session)), None)
        named.append((session, name, _At(was.name, was.cwd, name[len(was.name) + 1:], left=True) if was else None))
    leads = {(name[:-len(LEAD) - 1], folder_key(s.cwd)): teams.Team(name[:-len(LEAD) - 1], s.cwd, "")
             for s, name, _ in named if name.endswith(f"-{LEAD}") and s.cwd}
    gone: dict[tuple[str, str], list[tuple[str, str, _At | None]]] = defaultdict(list)
    for session, name, was in named:
        at = max((key for key, team in leads.items() if name.startswith(key[0] + "-")
                  and teams.in_team_folder(team, session.cwd)), key=lambda key: (len(key[0]), len(key[1])), default=None)
        # both fit "shop-web-ui": the removed team shop-web is meant, not a member web-ui of shop
        if at is not None and (was is None or len(at[0]) > len(was.team)):
            gone[at].append((session.session_id, name[len(at[0]) + 1:], was))
        elif was is not None:
            out[session.session_id] = was
    for at, those in gone.items():
        if len({member for _, member, _ in those}) < 2:  # one session that happens to be called so is no team
            out.update((sid, was) for sid, _, was in those if was is not None)
            continue
        for sid, member, _ in those:
            out[sid] = _At(leads[at].name, leads[at].cwd, member, saved=False)
    return out


# --- in plain words ------------------------------------------------------------------------------------

LITTLE = 10  # times more than before: no comparison, the period before had next to nothing


def against(now: float, then: float) -> str:
    """A figure against the period before: ▲ 23%, ▼ 5%, ▲ 3.2×, same; "" where the period before had less than a
    tenth of it ("+1040%" said nothing but that)."""
    if not then or now > then * LITTLE:
        return ""
    if now / then >= 2:
        return f"▲ {now / then:.1f}×".replace(".0×", "×")
    return stats.change(now, then).replace("+", "▲ ").replace("−", "▼ ")


def compared(use: PeriodUse) -> str:
    """The period before in a few words, under or beside the figures; "" for all time."""
    if use.whole or use.before is None:
        return ""
    then = use.before.tokens.total
    if not then:
        return f"nothing in the {use.days} days before"
    return f"against the {use.days} days before" if use.against() else f"too little in the {use.days} days before to compare"


def since_words(use: PeriodUse) -> str:
    """From when teams and hours are known, for a period with days that keep neither; "" otherwise."""
    if not use.nameless:
        return ""
    count = sum(use.nameless.values())
    return (f"Teams and hours are known since {use.named_from:%d %b %Y}: for {len(use.nameless)} earlier "
            f"day{'s' * (len(use.nameless) != 1)} only the day's sum was kept ({human(count)} tokens).")
