"""A made-up period for the stats pages' tests and pictures: teams at work over two weeks, some removed since, and
sessions outside teams, counted by teamstats itself. No files: the replies are made here, the same every run."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from tabmancer import history, stats, teams, teamstats
from tabmancer.sessions import Session
from tabmancer.tokens import Day, Event, Report, Tokens

O, S, H = "claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"
ROOT = "C:/work" if Path("C:/").exists() else "/work"
# team: (project, saved, {member: (cli, model, [(days ago, from hour, hours)...], context a reply, in thousands)})
TEAMS = {
    "shop": ("shop", True, {
        "lead": ("claude", O, [(6, 10, 4), (5, 9, 5), (4, 11, 3), (2, 9, 8), (1, 9, 6), (0, 9, 3)], 150),
        "api": ("claude", S, [(5, 10, 4), (2, 10, 8), (1, 10, 5), (0, 9, 2)], 210),
        "ui": ("agy", S, [(4, 12, 3), (2, 13, 5), (1, 9, 4)], 120),
        "tests": ("codex", S, [(2, 15, 4), (1, 12, 5), (0, 10, 2)], 110)}),
    "launch-page": ("docs-site", False, {
        "lead": ("claude", O, [(12, 13, 4), (11, 10, 5), (10, 9, 3)], 120),
        "copy": ("claude", S, [(11, 11, 4), (10, 10, 2)], 90),
        "shots": ("agy", S, [(11, 14, 3)], 80)}),
    "search": ("api-server", False, {
        "lead": ("claude", O, [(9, 9, 6), (8, 10, 5), (7, 14, 3)], 170),
        "index": ("claude", S, [(9, 11, 5), (8, 10, 7)], 190),
        "ranking": ("codex", S, [(8, 12, 5), (7, 14, 3)], 130)}),
    "billing": ("web-app", True, {
        "lead": ("claude", O, [(3, 9, 5), (1, 14, 4)], 130),
        "invoices": ("claude", S, [(3, 10, 6), (1, 15, 3)], 160)}),
}
MORE = (("checkout", 17, 9, False), ("mobile-beta", 14, 3, True), ("onboarding", 6, 12, False), ("infra", 7, 8, False),
        ("reports", 5, 6, True), ("api-limits", 5, 11, False))  # (team, members, first day ago, saved): real sizes
NAMES = ("lead", "api", "ui", "tests", "docs", "review", "data", "auth", "perf", "build", "design", "copy", "ops",
         "mail", "forms", "charts", "print")
ALONE = (("Rewrite the getting-started guide", "docs-site", S, [(5, 13, 1), (2, 10, 2)], 90),
         ("Speed up the nightly CSV import", "data-pipeline", O, [(8, 10, 1), (2, 6, 2), (1, 7, 2)], 110),
         ("Fix the login redirect loop", "web-app", S, [(3, 7, 1), (1, 6, 1), (0, 7, 1)], 80),
         ("Ask for notification permission at the right moment", "mobile-app", O, [(6, 15, 1), (5, 14, 1)], 120),
         ("Gather the release checklist", "release-notes", H, [(4, 8, 1), (2, 0, 1), (1, 10, 1)], 60),
         ("Route the power plane on the 4-layer board", "pcb-router", O, [(1, 1, 2), (0, 6, 1)], 140))
TOOLS = ("Bash", "Bash", "Bash", "Read", "Read", "Edit", "Grep", "Write", "mcp__docs__search")


def world(big: bool = False, days: int = 14, kept: int = 0, nameless: int = 0,
          last: date | None = None) -> tuple[Report, dict[str, Session], dict[str, teams.Team]]:
    """(report, sessions, saved teams). big: ten teams, up to 17 members. kept: that many of the first days with
    work are told by the history, with teams and hours; nameless: the first of those with the sum alone."""
    last = last or date(2026, 12, 24)
    made = dict(TEAMS)
    dice = random.Random(3)
    for name, many, first, saved in MORE if big else ():
        made[name] = (name, saved, {
            who: (("claude", "claude", "agy", "codex")[k % 4], O if k % 3 == 0 else S,
                  [(first - d, 9 + dice.randint(0, 5), dice.randint(1, 5)) for d in range(dice.randint(1, 4))
                   if first - d >= 0], dice.randint(60, 220)) for k, who in enumerate(NAMES[:many])})
    report = Report(last - timedelta(days=days - 1), days)
    sessions: dict[str, Session] = {}
    saved_teams: dict[str, teams.Team] = {}

    def work(sid: str, cwd: str, title: str, cli: str, model: str, spans, size: int) -> None:
        dice, context, times = random.Random(sid), 30_000, []
        for back, hour, hours in spans:
            day = last - timedelta(days=back)
            if day < report.first:
                continue
            at = datetime(day.year, day.month, day.day, hour)
            end = at + timedelta(hours=hours)
            while at < end:
                context = min(size * 1000, context + dice.randint(1000, 5000))
                use = Tokens(2, dice.randint(500, 6000), context, dice.randint(150, 3000))
                report.cells.setdefault((sid, day.toordinal()), Tokens()).add(use)
                report.models.setdefault(model, Tokens()).add(use)
                report.events.append(Event(sid, int(at.timestamp()), model, use, [dice.choice(TOOLS)], []))
                times.append(at)
                at += timedelta(seconds=dice.randint(70, 240))
        if not times:
            return
        report.folders[sid], report.clis[sid] = cwd, cli
        tag = f"[tabmancer:{title}] " if cli != "claude" else ""
        sessions[sid] = Session(sid, Path(f"{sid}.jsonl"), cwd=cwd, title="" if tag else title,
                                first_prompt=f"{tag}Read your role and begin", cli=cli, model=model,
                                started=times[0].astimezone(timezone.utc), last_active=times[-1].astimezone(timezone.utc))

    for team, (project, saved, who) in made.items():
        cwd = f"{ROOT}/{project}"
        if saved:
            saved_teams[team] = teams.Team(team, cwd, "Made up", [
                teams.Member(name, lead=name == "lead", cli=v[0]) for name, v in who.items()])
        for name, (cli, model, spans, size) in who.items():
            work(f"{team}-{name}-id", cwd, f"{team}-{name}", cli, model, spans, size)
    for n, (title, project, model, spans, size) in enumerate(ALONE):
        work(f"alone-{n}-id", f"{ROOT}/{project}", title, "claude", model, spans, size)
    report.events.sort(key=lambda e: e.at)
    if kept or nameless:
        _keep(report, sessions, saved_teams, kept, nameless)
    return report, sessions, saved_teams


def _keep(report: Report, sessions, saved, kept: int, nameless: int) -> None:
    worked = sorted({ordinal for _, ordinal in report.cells})[:max(kept, nameless)]
    rows = teamstats.kept(report, worked, sessions, saved)
    archive = {}
    for i, ordinal in enumerate(worked):
        archive[ordinal] = report.day(ordinal)
        archive[ordinal].teams = None if i < nameless else rows[ordinal]
    report.cells = {cell: use for cell, use in report.cells.items() if cell[1] not in archive}
    report.events = [e for e in report.events if date.fromtimestamp(e.at).toordinal() not in archive]
    report.archive = archive
    report.models = {}
    for one in [*(e for e in report.events), ]:
        report.models.setdefault(one.model, Tokens()).add(one.use)
    for day in archive.values():
        for model, use in day.models.items():
            report.models.setdefault(model, Tokens()).add(use)
    for counted in ("activity", "_told", "_stamps", "_stretches", "by_day"):  # of the replies it had before
        report.__dict__.pop(counted, None)


def older(report: Report, sessions, saved, empty: int = 20, claude: int = 6, nameless: int = 5,
          part: int = 4) -> Report:
    """The same count as a long-kept one: before its days `empty` with a number of sessions alone and `claude` told
    by Claude Code's own record; of its own days with work the first `nameless` kept without teams, their files
    gone, and of the next `part` one session's files gone. Tokens, time and tools of its own days stay as they are."""
    worked = sorted({ordinal for _, ordinal in report.cells})
    rows = teamstats.kept(report, worked, sessions, saved)
    kept = {ordinal: report.day(ordinal) for ordinal in worked}
    for ordinal in worked[nameless:]:
        kept[ordinal].teams = rows[ordinal]
    first = report.first.toordinal()
    for i in range(empty):
        kept[first - claude - empty + i] = Day(sessions=2 + i % 5, calls=30 * i, source="claude")
    for i in range(claude):
        use = {O: Tokens(unsplit=40_000_000 + i * 9_000_000), S: Tokens(unsplit=22_000_000 - i * 3_000_000)}
        kept[first - claude + i] = Day(Tokens(unsplit=sum(u.unsplit for u in use.values())), use, sessions=3 + i,
                                       calls=400, source="claude")
    gone = {(sid, ordinal) for sid, ordinal in report.cells if ordinal in worked[:nameless]}
    for ordinal in worked[nameless:nameless + part]:
        ids = sorted(sid for sid, day in report.cells if day == ordinal)
        if len(ids) > 1:
            gone.add((ids[0], ordinal))
    out = Report(report.first - timedelta(days=empty + claude), report.days + empty + claude, folders=report.folders,
                 clis=report.clis, whole=True, cells={cell: use for cell, use in report.cells.items() if cell not in gone},
                 events=[e for e in report.events if (e.session, date.fromtimestamp(e.at).toordinal()) not in gone])
    return history.attach(out, kept)


def period(big: bool = False, days: int = 14, kept: int = 0, nameless: int = 0,
           before: stats.Before | None = None, long: bool = False) -> teamstats.PeriodUse:
    """long: with older days before it and some files gone (older)."""
    report, sessions, saved = world(big, days, kept, nameless)
    if long:
        report = older(report, sessions, saved)
        days = report.days
    out = teamstats.period(report, sessions, saved, before)
    out.now = (days - 1) * 24 + 13  # the same picture at any time of the day
    return out
