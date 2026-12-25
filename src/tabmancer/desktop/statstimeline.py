"""The stats window's first page: the period as lanes (StatsTimeline). A lane a team, its head at the front, blocks
where it worked, thicker where it used more; what you did outside teams in grey under them. The day under the
pointer opens in place and shows its hours; a click keeps it open. A team opens into its members. By project (set_by)
a lane is a project instead: what older days, which kept no team, are told by.

It draws a teamstats.PeriodUse and nothing else: no counting, no reading. Everything on it can be asked: the pointer
says the exact numbers, a click (or the arrow keys and Enter) picks a day, an hour, a team, a member, a session or
a project; the last two are for the window to act on (picked_session, picked_project)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QWheelEvent
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from .. import clis, context, teamstats
from ..teamstats import MemberUse, PeriodUse, ProjectUse, SessionUse, TeamUse
from ..tokens import duration, human
from . import faces, look
from .paint import mixed, tinted
from .statslook import DIM, INK, LIGHT, MIDDLE, NORMAL, OWN, QUIET, RIGHT, SEMI, SOFT, cut, hair, say, wide

SIDE = 40  # the page's margin at both sides
NAMES = 214  # where the days begin
TOP = 118  # where the lanes begin, under the figures and the days' names
ROW, ROW_LEAST = 62, 30  # a lane's height: as much as there is room for, then they scroll
MEMBER = 26
PLACE = 40  # by project: a lane's height where there are more of them than fit
WORK = 52  # the row of the time at work
DETAIL = 88  # what was done on the day or by the member picked, at least
LINE_ = 20  # a line of it
STEPS = (1, 2, 3, 6, 12, 24)  # hours a block can stand for
BLOCK = 5.0  # a block is at least this wide, or stands for more hours
OPENING = 0.18  # seconds a day takes to open
TICK = 16  # ms
DWELL = 70  # ms the pointer rests on another day before it opens: passing over the page opens nothing
LANE = "#1d1f24"  # a lane's middle line
UNDER = "#17181c"  # the days' edges, a member's line
NOTHING = "Nothing was counted in this period."
PROJECT = "project/"  # before a project's key where a team's stands


@dataclass
class Row:
    """A lane: a team, a member of an open one, what no team did, what has no name; or a project."""

    kind: str  # team, member, own, unknown, nameless, project, unplaced (nobody kept its
    # project), others (the small projects together: it opens into a lane each, minor)
    name: str
    tint: str
    tokens: int
    days: dict[int, int]
    hours: dict[int, int]
    team: TeamUse | None = None
    member: MemberUse | ProjectUse | None = None
    y: float = 0.0  # its top, before scrolling
    tall: float = 0.0
    blocks: dict[int, dict[int, list[tuple[int, int]]]] = field(default_factory=dict)  # step -> day -> (hour, tokens)

    @property
    def id(self) -> tuple[str, str, str]:
        return self.kind, self.owner, self.member.name if self.member and self.owner else ""

    @property
    def small(self) -> bool:
        return self.kind in ("member", "minor")

    @property
    def owner(self) -> str:
        """Its team's key, a project's own; "": neither."""
        return self.team.key if self.team else PROJECT + self.member.key if self.kind in ("project", "minor") else ""

    def of_day(self, day: int, step: int) -> list[tuple[int, int]]:
        """Its blocks on a day: (first hour, tokens), `step` hours each; a day known by its sum alone is one."""
        made = self.blocks.get(step)
        if made is None:
            made = self.blocks[step] = {}
            sums: dict[int, dict[int, int]] = {}
            for hour, count in self.hours.items():
                slots = sums.setdefault(hour // 24, {})
                at = hour % 24 // step * step
                slots[at] = slots.get(at, 0) + count
            for at_day, slots in sums.items():
                made[at_day] = sorted(slots.items())
        return made.get(day, [])


@dataclass
class Spot:
    """Something on the page that can be asked and clicked."""

    box: QRectF
    kind: str  # row, day, hour, session, project, figure, model, work
    what: object
    said: Callable[[], str]


class StatsTimeline(QWidget):
    picked_session = Signal(str)  # a session's id: the window shows it in the list
    picked_project = Signal(str)  # a folder key: the period of that project alone

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.use: PeriodUse | None = None
        self.tints: dict[str, str] = {}
        self.by = "teams"  # or projects
        self.hues: dict[str, str] = {}  # a project's folder key -> its colour
        self.mode = "full"
        self.opened: set[str] = set()  # the teams opened into their members
        self.others = False  # the small projects opened
        self.day = -1  # the day that is open; -1: none
        self.kept = False  # ...by a click or the keys: the pointer opens no other
        self.hour: int | None = None  # an hour of it picked (of the period)
        self.member: tuple[str, str] | None = None  # a member picked: (team key, name)
        self.at: tuple[str, object] | None = None  # what the keys are on: (row, its id) or (session, its id)
        self.share: dict[int, float] = {}  # how far each day is open, 0 to 1
        self.scrolled = 0.0
        self.over: Spot | None = None
        self.spots: list[Spot] = []
        self.rows: list[Row] = []
        self._untouched = True  # no lane opened or closed by hand yet
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(880, 520)
        self._timer = QTimer(self)
        self._timer.setInterval(TICK)
        self._timer.timeout.connect(self._step)
        self._dwell = QTimer(self)
        self._dwell.setSingleShot(True)
        self._dwell.setInterval(DWELL)
        self._dwell.timeout.connect(self._dwelt)
        self._next = -1

    # --- what it shows ------------------------------------------------------------------------------

    def set_by(self, by: str) -> None:
        """Its lanes: the teams, or the projects."""
        if by != self.by:
            self.by, self.member, self.at, self.scrolled = by, None, None, 0.0
            self.spots, self.over = [], None
            self._lay_out()

    def set_use(self, use: PeriodUse, tints: dict[str, str], hues: dict[str, str] | None = None) -> None:
        """A period counted: shown with its busiest day open. What was open or picked stays where the new count
        still has it (the same period counted again, or narrowed to a project)."""
        self.hues = hues or {}
        same = self.use is not None and (self.use.first, self.use.days) == (use.first, use.days)
        self.use, self.tints = use, tints
        self.spots, self.over = [], None  # the old count's: a click before the next paint asks nothing
        self.opened &= {t.key for t in use.teams}
        if same and not self.kept and self.day >= 0 and not use.daily[self.day]:
            same = False  # nothing of what is shown now was done on that day: another one opens
        if self.member and self._member(*self.member) is None:
            self.member = None
        if not same:
            self.scrolled, self.hour, self.kept = 0.0, None, False
            self.day = max(range(use.days), key=use.daily.__getitem__) if any(use.daily) else -1
            self.share = {self.day: 1.0} if self.day >= 0 else {}
        self._lay_out()
        if self.at and self.at not in [("row", row.id) for row in self.rows] and not (
                self.at[0] == "session" and self.at[1] in use.sessions):
            self.at = None

    def set_motion(self, mode: str) -> None:
        self.mode = mode
        if mode != "full":
            self._settle()

    @property
    def start(self) -> int:
        """The first day drawn: all time begins with the first one that has a token."""
        return self.use.began if self.use is not None and self.use.whole else 0

    def _member(self, team: str, name: str) -> MemberUse | ProjectUse | None:
        if self.use is not None and team.startswith(PROJECT):
            return next((lane for lane in self.use.project_lanes if PROJECT + lane.key == team), None)
        if self.use is not None and not team:  # what no team did
            return self.use.alone if self.use.alone.use.total else None
        found = self.use.team(team) if self.use else None
        return next((m for m in found.members if m.name == name), None) if found else None

    def _lay_out(self) -> None:
        """The lanes, top to bottom: the teams that are, the most used first, then the removed ones, then the rest."""
        use = self.use
        if use is None:
            return
        rows: list[Row] = []
        by_team = self.by == "teams"
        ordered = sorted(use.teams, key=lambda t: (not t.saved, -t.use.total)) if by_team else []
        if self._untouched and ordered:  # the first team open, where that pushes no other lane off the page
            rest = bool(use.alone.use.total) + bool(use.unknown.use.total) + bool(use.nameless)
            tall = (len(ordered) + rest) * ROW_LEAST + len(ordered[0].members) * MEMBER + 12
            self.opened = {ordered[0].key} if tall <= self._room() else set()
        for team in ordered:
            tint = self.tints.get(team.name, OWN)
            rows.append(Row("team", team.name, tint, team.use.total, team.days, team.hours, team))
            if team.key in self.opened:
                rows += [Row("member", m.name, tint, m.use.total, m.days, m.hours, team, m) for m in team.members]
        if by_team and use.alone.use.total:
            rows.append(Row("own", "on your own", OWN, use.alone.use.total, use.alone.days, use.alone.hours, member=use.alone))
        if by_team and use.unknown.use.total:
            rows.append(Row("unknown", "no longer listed", QUIET, use.unknown.use.total, use.unknown.days,
                            use.unknown.hours, member=use.unknown))
        if by_team and use.nameless:
            rows.append(Row("nameless", "names not kept", QUIET, sum(use.nameless.values()), use.nameless, {}))
        if not by_team:
            rows = self._projects(use)
        members = sum(row.small for row in rows)
        lanes = len(rows) - members
        gaps = 4 + 8 * (len(self.opened) if by_team else self.others)
        self.slim = False
        if lanes:
            row = clamp_to((self._room() - members * MEMBER - gaps) / lanes, ROW_LEAST, ROW)
            self.slim = row < 48
            y = 4.0
            for i, one in enumerate(rows):
                one.y, one.tall = y, MEMBER if one.small else row
                y += one.tall
                if one.small and (i + 1 == len(rows) or not rows[i + 1].small):
                    y += 8
            self.tall = y
        else:
            self.tall = 0.0
        self.rows = rows
        self._peaks: dict[tuple[str, int], int] = {}
        self.scrolled = clamp_to(self.scrolled, 0, self._most())
        self.update()

    def _projects(self, use: PeriodUse) -> list[Row]:
        """The lanes by project: as many as there is room for, what nobody kept one of, and the small ones as one."""
        lanes = [lane for lane in use.project_lanes if lane.key and lane.use.total]
        lost = next((lane for lane in use.project_lanes if not lane.key and lane.use.total), None)
        fit = max(4, int(self._room() / PLACE) - (lost is not None))
        big, rest = (lanes, []) if len(lanes) <= fit else (lanes[:fit - 1], lanes[fit - 1:])
        rows = [Row("project", lane.name, self.hues.get(lane.key, OWN), lane.use.total, lane.days, lane.hours, member=lane)
                for lane in big]
        if lost:
            rows.append(Row("unplaced", "not kept", QUIET, lost.use.total, lost.days, {}))
        if rest:
            days, hours = Counter(), Counter()
            for lane in rest:
                days.update(lane.days)
                hours.update(lane.hours)
            rows.append(Row("others", f"{len(rest)} more", OWN, sum(days.values()), dict(days), dict(hours)))
            if self.others:
                rows += [Row("minor", lane.name, self.hues.get(lane.key, OWN), lane.use.total, lane.days, lane.hours, member=lane)
                         for lane in rest]
        return rows

    def _foot(self) -> float:
        """Where the closing lines begin: models and tools, projects, and since when names are known."""
        return self.height() - (72 if self._since() else 52)

    def _since(self) -> str:
        """The last line: since when teams are known, and what was before the first day drawn."""
        use = self.use
        if use is None:
            return ""
        early = use.sessions_before if self.start else 0
        return " ".join(filter(None, (teamstats.since_words(use), early and (
            f"Of the days before {use.date(self.start):%d %b %Y} only the number of sessions is known: {early:,}."))))

    def _room(self) -> float:
        """How much height the lanes have."""
        return self._foot() - 20 - DETAIL - WORK - TOP

    def _most(self) -> float:
        over = self.tall - max(self._room(), 60)
        return over if over > 1 else 0.0

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._lay_out()

    # --- the days ------------------------------------------------------------------------------------

    def _wide(self) -> float:
        """An open day's width."""
        return clamp_to((self.width() - SIDE - NAMES) * 0.38, 240, 360)

    def _days(self, share: dict[int, float]) -> tuple[list[float], list[float]]:
        """(left edge, width) of each day, for how far each is open. The whole is always as wide."""
        use, whole, start = self.use, self.width() - SIDE - NAMES, self.start
        days = use.days - start
        plain = whole / days
        if days == 1:
            return [float(NAMES)] * use.days, [0.0] * start + [whole]
        some = min(1.0, sum(share.values()))
        narrow = plain + ((whole - self._wide()) / (days - 1) - plain) * some
        size = [0.0] * start + [narrow] * days
        for day, far in share.items():
            if start <= day < use.days:
                size[day] = narrow + (max(self._wide(), plain) - narrow) * far
        fit = whole / sum(size)
        lefts, x = [], float(NAMES)
        for i, one in enumerate(size):
            size[i] = one * fit
            lefts.append(x)
            x += size[i]
        return lefts, size

    def day_at(self, x: float) -> int:
        """The day at x as the page will be once it has settled: a day that opens stays under the pointer."""
        if self.use is None or not NAMES <= x < self.width() - SIDE:
            return -1
        lefts, size = self._days({self.day: 1.0} if self.day >= 0 else {})
        return next((i for i, left in enumerate(lefts) if left <= x < left + size[i]), -1)

    def open_day(self, day: int, kept: bool = False) -> None:
        if self.use is None or day == self.day and kept == self.kept:
            return
        if day != self.day:
            self.hour = None
            if self.at and self.at[0] == "session":
                self.at = None  # it was that day's
        self.day, self.kept = day, kept
        if self.mode != "full" or not self.isVisible():
            self._settle()
        elif not self._timer.isActive():
            self._timer.start()
        self.update()

    def _settle(self) -> None:
        self._timer.stop()
        self.share = {self.day: 1.0} if self.day >= 0 else {}
        self.update()

    def _step(self) -> None:
        by = TICK / 1000 / OPENING
        for day in {*self.share, self.day} - {-1}:
            far = self.share.get(day, 0.0) + (by if day == self.day else -by)
            if far <= 0:
                self.share.pop(day, None)
            else:
                self.share[day] = min(1.0, far)
        if self.share == ({self.day: 1.0} if self.day >= 0 else {}):
            self._timer.stop()
        self.update()

    def _dwelt(self) -> None:
        if not self.kept and self._next >= 0:
            self.open_day(self._next)

    # --- drawn ---------------------------------------------------------------------------------------

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.fillRect(self.rect(), QColor(look.GROUND))
        self.spots = []
        use = self.use
        if use is None:
            return
        if not use.total.total:
            say(p, self.width() / 2, self.height() / 2, NOTHING, 15, DIM, side=MIDDLE)
            return
        self._figures(p, use)
        eased = {day: far * far * (3 - 2 * far) for day, far in self.share.items()}
        lefts, size = self._days(eased)
        bottom = TOP + min(self.tall, max(self._room(), 60))
        self._calendar(p, use, lefts, size, eased, bottom)
        p.save()
        p.setClipRect(QRectF(0, TOP - 6, self.width(), bottom - TOP + 6))
        for row in self.rows:
            y = TOP + row.y - self.scrolled
            if y + row.tall >= TOP - 6 and y + (row.tall - 4) / 2 + 10 <= bottom + 1:  # not the top of one cut off
                self._lane(p, use, row, y, lefts, size, eased, bottom)
        p.restore()
        if self._most():
            self._thumb(p, bottom)
        self._work(p, use, lefts, size, eased, bottom)
        self._detail(p, use, lefts, bottom + WORK)
        self._closing(p, use)

    def _figures(self, p: QPainter, use: PeriodUse) -> None:
        """The totals, one thin strip."""
        change, total, x = use.against(), use.total, float(SIDE)
        read = f"{100 * total.cache_read / (total.total - total.unsplit):.0f}%" if total.total > total.unsplit else ""
        rows = [(human(total.total), "tokens", change.get("tokens", ""), self._tokens_said),
                (hours_of(use.seconds), "at work", change.get("seconds", ""), lambda: (
                    f"{duration(use.seconds)} at work on {some(use.active_days, 'day')}, "
                    f"{duration(use.seconds / max(1, use.active_days))} a day\nWork side by side is counted once.")),
                (f"{use.session_count:,}", "sessions" if use.session_count != 1 else "session", change.get("sessions", ""),
                 lambda: f"{some(use.session_count, 'session')}, {duration(use.session_seconds)} at work on average"
                 + "".join(f"\nThe longest: {which}, {much}" for what, much, which in use.records if what == "Longest session")
                 + ("\nOn the days told by the history a session counts once for each day." if use.nameless
                    or any(m.sessions > len(m.ids) for m in (use.alone, *(m for t in use.teams for m in t.members))) else "")),
                (f"{len(use.projects):,}", "projects" if len(use.projects) != 1 else "project", change.get("projects", ""),
                 lambda: "\n".join(f"{name}: {spent.total:,} tokens" for _, name, spent in use.projects[:12]))]
        if read:
            rows.append((read, "read again from the cache", "", self._tokens_said))
        for figure, what, moved, said in rows:
            start = x
            x = say(p, x, 36, figure, 22, INK, LIGHT)
            x = say(p, x + 6, 36, what, 13, DIM)
            if moved:
                x = say(p, x + 7, 36, moved, 12, SOFT)
            self.spots.append(Spot(QRectF(start, 12, x - start, 32), "figure", what, said))
            x += 28
        words = teamstats.compared(use)
        if words and x + wide(words, 12) < self.width() - SIDE:
            say(p, self.width() - SIDE, 36, words, 12, QUIET, side=RIGHT)

    def _tokens_said(self) -> str:
        total = self.use.total
        out = [f"{total.total:,} tokens"]
        for name, count in (("read again from the cache", total.cache_read), ("written to the cache", total.cache_write),
                            ("fresh input", total.input), ("written by the models", total.output),
                            ("not split (Claude Code's own record)", total.unsplit)):
            if count:
                out.append(f"{count:,} {name}, {percent(count, total.total)}")
        words = teamstats.compared(self.use)
        return "\n".join([*out, words[:1].upper() + words[1:] + "."] if words else out)

    def _calendar(self, p: QPainter, use: PeriodUse, lefts: list[float], size: list[float], eased: dict[int, float],
                  bottom: float) -> None:
        free = -math.inf  # where the last name ended: on a long period only some days are named
        names = min((s for i, s in enumerate(size) if s and not eased.get(i)), default=size[-1])
        for i in range(self.start, use.days):
            day, x, w, far = use.date(i), lefts[i], size[i], eased.get(i, 0.0)
            if far > 0:
                p.fillRect(QRectF(x, TOP - 58, w, bottom - TOP + 56 + WORK), tinted("#ffffff", 11 * far))
            if names >= 14 or day.day == 1:
                hair(p, x, TOP - 6, x, bottom + WORK - 6, UNDER)
            if far < 0.5:
                seen = int(255 * (1 - 2 * far))
                quiet, clear = (QUIET, DIM) if day.weekday() >= 5 else (DIM, SOFT)
                if names >= 26:
                    say(p, x + w / 2, TOP - 32, f"{day:%a}", 12, tinted(quiet, seen), side=MIDDLE)
                    say(p, x + w / 2, TOP - 15, f"{day.day}", 12, tinted(clear, seen), side=MIDDLE)
                elif names >= 15:
                    say(p, x + w / 2, TOP - 15, f"{day.day}", 11, tinted(clear, seen), side=MIDDLE)
                    if day.day == 1 or i == self.start:
                        say(p, x + 2, TOP - 32, f"{day:%b}", 12, tinted(SOFT, seen))
                elif (day.weekday() == 0 if names >= 6 else day.day == 1) and x >= free:
                    words = f"{day:%d %b}" if names >= 6 else f"{day:%b %Y}"
                    if x + wide(words, 12) < min((lefts[d] for d in eased if d > i), default=self.width()):
                        free = say(p, x, TOP - 15, words, 12, tinted(DIM, seen)) + 12
            else:
                seen = int(255 * (2 * far - 1))
                end = say(p, x + 14, TOP - 34, f"{day:%A %d %b}", 17, tinted(INK, seen), SEMI)
                tag = ("busiest day" if use.daily[i] == max(use.daily) else
                       "longest day" if use.day_seconds[i] and use.day_seconds[i] == max(use.day_seconds) else "")
                if tag and end + wide(tag, 12) + 24 < x + w:
                    say(p, x + w - 12, TOP - 34, tag, 12, tinted(SOFT, seen), side=RIGHT)
                if self._timed(i):
                    for hour in (6, 12, 18):
                        at = x + hour / 24 * w
                        hair(p, at, TOP - 6, at, bottom, "#1f2126")
                        say(p, at, TOP - 12, f"{hour:02d}", 11, tinted(DIM, seen), side=MIDDLE)
            self.spots.append(Spot(QRectF(x, TOP - 58, w, bottom - TOP + 52 + WORK), "day", i,
                                   lambda i=i: self._day_said(i)))

    def _timed(self, i: int) -> bool:
        """Whether anything of a day is known by the hour."""
        day = self.use.by_day[i] if i < len(self.use.by_day) else None
        return day is not None and (bool(day.hours) or any(day.work))

    def _day_said(self, i: int) -> str:
        use = self.use
        return (f"{use.date(i):%A %d %b %Y}\n{use.daily[i]:,} tokens"
                + (f", {duration(use.day_seconds[i])} at work" if use.day_seconds[i] else "")
                + (f", {some(use.day_sessions[i], 'session')}" if use.day_sessions[i] else ""))

    def _peak(self, kind: str, team: str, step: int) -> int:
        """The most a block of these lanes has: teams and the rest against each other, members in their team."""
        key = (kind + team, step)
        if key not in self._peaks:
            rows = [r for r in self.rows if (r.kind == "member" and r.team.key == team if kind == "member" else r.small == (kind == "minor"))]
            tops = [count for r in rows for day in ({h // 24 for h in r.hours}) for _, count in r.of_day(day, step)]
            tops += [round(count * step / 24) for r in rows if not r.hours for count in r.days.values()]
            self._peaks[key] = max(tops, default=1) or 1
        return self._peaks[key]

    def _lane(self, p: QPainter, use: PeriodUse, row: Row, y: float, lefts: list[float], size: list[float],
              eased: dict[int, float], bottom: float) -> None:
        team, member, tall = row.team, row.member, row.tall
        small, on = row.small, self.at == ("row", row.id)
        mid = y + (tall - 4) / 2
        picked = member is not None and self.member == (row.owner, member.name)
        whole = QRectF(0, max(y, TOP - 6), self.width(), min(tall, bottom - y))
        if on or self.over is not None and self.over.kind == "row" and self.over.what == row.id:
            p.fillRect(QRectF(SIDE - 12, y, NAMES - SIDE + 2, tall - 4), tinted("#ffffff", 16 if on else 9))
        if picked:
            p.fillRect(QRectF(SIDE + (30 if small else -12), y + 3, 2, tall - 10), QColor(look.accent()))
        if row.kind == "team":
            r = 8.5 if self.slim else 11
            state = "idle" if not team.saved else "working" if team.last == use.days - 1 else "waiting"
            lead = team.members[0]
            self._face(p, SIDE + 12, mid + (1 if self.slim else 0), r, lead.cli, row.tint, state, lead.lead,
                       f"{team.name}/{lead.name}")
        elif row.kind == "member":
            self._face(p, SIDE + 42, mid, 7.5, member.cli, row.tint, "waiting" if team.saved else "idle", member.lead,
                       f"{team.name}/{member.name}")
        elif row.kind in ("project", "minor"):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(row.tint))
            p.drawEllipse(QPointF(SIDE + (42 if small else 12), mid), *((3.5, 3.5) if small else (5, 5)))
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#4b4e56"))
            for k in range(3):
                p.drawEllipse(QPointF(SIDE + 5 + k * 7, mid), 2, 2)
        strong = row.kind in ("team", "project")
        inks = INK if strong else SOFT
        count = human(row.tokens)
        if small or self.slim:
            x = SIDE + (58 if small else 34)
            end = say(p, NAMES - 14, mid + 4.5, count, 12, DIM, side=RIGHT)
            say(p, x, mid + 4.5, row.name, 13 if small else 14, inks, SEMI if strong else NORMAL,
                room=end - wide(count, 12) - 8 - x)
        else:
            say(p, SIDE + 34, mid - 1, row.name, 15, inks, SEMI if strong else NORMAL, room=NAMES - SIDE - 44)
            say(p, SIDE + 34, mid + 16, f"{count}  {percent(row.tokens, use.total.total)}", 12, DIM)
        self.spots.append(Spot(whole.intersected(QRectF(SIDE - 12, y, NAMES - SIDE + 2, tall)), "row", row.id,
                               lambda row=row: self._row_said(row)))
        hair(p, NAMES, mid, self.width() - SIDE, mid, UNDER if small else LANE)
        half = 9 if small else min(23.0, tall / 2 - 4)
        kind, key = (row.kind, team.key if team else "") if small else ("", "")
        p.setPen(Qt.PenStyle.NoPen)
        colour = tinted(row.tint, 190 if small else 255)
        faint = tinted(row.tint, 60)
        for i, spent in row.days.items():
            far, w = eased.get(i, 0.0), size[i]
            step = 1 if far > 0.5 else next((s for s in STEPS if w * s / 24 >= BLOCK), 24)
            found = row.of_day(i, step)
            timed = bool(found)
            if not timed:
                found, step = [(0, spent)], 24  # only the day's sum is known
            peak = self._peak(kind, key, step)
            number = wide(human(spent), 12 if small else 13 if self.slim else 14, NORMAL if small else SEMI) + 20 if not timed and far > 0.5 else 0
            for hour, count in found:
                thick = max(2.5, math.sqrt(min(1.0, count / peak)) * 2 * half)  # its square root: small work shows too
                box = QRectF(lefts[i] + number + hour / 24 * w + 0.5, mid - thick / 2, max(1.2, w * step / 24 - 1 - number - (12 if number else 0)), thick)
                other = self.hour is not None and far > 0.5 and self.hour != i * 24 + hour
                p.setBrush(faint if other else colour)
                p.drawRoundedRect(box, 1.5, 1.5) if thick > 3 and box.width() > 3 else p.drawRect(box)
                if timed and far > 0.5 and TOP <= mid <= bottom:
                    at = i * 24 + hour
                    self.spots.append(Spot(QRectF(box.x(), mid - half - 2, box.width() + 1, 2 * half + 4), "hour", at,
                                           lambda row=row, at=at, count=count: self._hour_said(row, at, count)))
        i = self.day
        far = eased.get(i, 0.0)
        if far > 0.5 and row.days.get(i):  # the open day's sum, on the side where no block is
            seen = int(255 * (2 * far - 1))
            whole_day = not any(row.hours.get(i * 24 + h) for h in range(24))  # its block begins after the number
            early = any(row.hours.get(i * 24 + h) for h in range(6))
            say(p, lefts[i] + (size[i] - 12 if early else 12), mid + (4.5 if whole_day else -3 if small else -6), human(row.days[i]),
                12 if small else 13 if self.slim else 14, tinted(SOFT if small else INK, seen),
                NORMAL if small else SEMI, RIGHT if early else Qt.AlignmentFlag.AlignLeft)

    @staticmethod
    def _face(p: QPainter, x: float, y: float, r: float, cli: str, tint: str, state: str, lead: bool, key: str) -> None:
        p.save()
        faces.head(p, QPointF(x, y), r, cli, tint, state, 255, lead=lead, seen=r, key=key)
        faces.eyes(p, QPointF(x, y), r, state, 255, seen=r, key=key)
        p.restore()

    def _row_said(self, row: Row) -> str:
        use, member = self.use, row.member
        out = [f"{row.name}: {row.tokens:,} tokens, {percent(row.tokens, use.total.total)} of the period"]
        if row.kind == "nameless":
            return "\n".join([out[0], teamstats.since_words(use)])
        if row.kind == "others":
            return "\n".join([out[0], "The projects with the least, together", "Click: closed again" if self.others else "Click: a lane each"])
        if row.kind == "unplaced":
            return "\n".join([out[0], "Nobody kept which project they went to: only the day's sum and its models."])
        if row.kind == "unknown":
            return "\n".join([out[0], "Their sessions are in no list any more: no name, so no team."])
        whose = row.team if row.kind == "team" else member
        days = some(len(whose.days), "day")
        out.append(f"{duration(whose.seconds)} at work on {days}" if row.kind != "own" else f"on {days}")
        if row.kind == "team":
            out.append(some(len(row.team.members), "member") + ("" if row.team.saved else ". Removed since: known by its sessions' names"))
            out.append("Click: its members" if row.team.key not in self.opened else "Click: closed again")
        elif row.kind in ("project", "minor"):
            out.insert(1, member.folder)
            of = [(use.team(key), count) for key, count in sorted(whose.teams.items(), key=lambda one: -one[1]) if key]
            out += [f"{team.name}: {percent(count, row.tokens)}" for team, count in of[:4] if team]
            out.append("Click: what is known of it")
        else:
            if row.kind == "member":
                out.append(", ".join(filter(None, (clis.label(member.cli), context.short_model(member.model, 40) if member.model else "",
                                                   "not in the team any more" if member.left else ""))))
            if member.ids and member.sessions == len(member.ids):
                out.append(some(member.sessions, "session"))  # the kept days' are counted by the day, so not said
            out.append("Click: its sessions")
        return "\n".join(filter(None, out))

    def _hour_said(self, row: Row, at: int, count: int) -> str:
        whose = f"{row.team.name}, {row.name}" if row.kind == "member" else row.name
        return f"{whose}\n{self._hour_words(at)}: {count:,} tokens"

    def _hour_words(self, at: int) -> str:
        return f"{self.use.date(at // 24):%a %d %b} {at % 24:02d}:00 to {(at + 1) % 24:02d}:00"

    def _thumb(self, p: QPainter, bottom: float) -> None:
        room = bottom - TOP
        long = max(28.0, room * room / self.tall)
        y = TOP + (room - long) * self.scrolled / self._most()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#3a3d44"))
        p.drawRoundedRect(QRectF(self.width() - 16, y, 4, long), 2, 2)

    def _work(self, p: QPainter, use: PeriodUse, lefts: list[float], size: list[float], eased: dict[int, float],
              bottom: float) -> None:
        most = max(use.day_seconds, default=0) or 1
        base = bottom + 26
        say(p, SIDE + 34, base - 4, "at work", 13, SOFT)
        for i, seconds in enumerate(use.day_seconds):
            if not seconds:
                continue
            w, far = size[i], eased.get(i, 0.0)
            edge = min(5.0, w * 0.12)
            tall = max(1.0, 18 * seconds / most)
            hours = use.by_day[i].work if far > 0.5 and i < len(use.by_day) else []
            if any(hours):  # the open day's, hour by hour
                for hour, much in enumerate(hours):
                    if much:
                        high = max(1.0, 18 * min(1.0, much / 3600))
                        p.fillRect(QRectF(lefts[i] + hour / 24 * w + 0.5, base - high, max(1.2, w / 24 - 1), high), mixed("#3d414a", SOFT, far))
            else:
                p.fillRect(QRectF(lefts[i] + edge, base - tall, w - 2 * edge, tall), mixed("#3d414a", SOFT, far))
            words = duration(seconds) if w > 60 else hours_of(seconds)
            if wide(words, 11) <= w - 1:
                say(p, lefts[i] + w / 2, base + 16, words, 11, mixed(QUIET, INK, far), side=MIDDLE)

    # --- what was done -------------------------------------------------------------------------------

    def _done(self) -> tuple[str, list[tuple[SessionUse, int]], str]:
        """(heading, sessions with their tokens, what to say when there are none) for what is picked: a member's,
        an hour's, else the open day's."""
        use = self.use
        if self.member is not None:
            member = self._member(*self.member)
            team, lane = use.team(self.member[0]), isinstance(member, ProjectUse)
            found = [(use.sessions[sid], use.sessions[sid].use.total) for sid in member.ids if sid in use.sessions]
            whose = member.name if lane else f"{team.name}, {member.name}" if team else "On your own"
            head = f"{whose}: {human(member.use.total)} tokens, {duration(member.seconds)} at work on {some(len(member.days), 'day')}"
            if team and member.model:
                head += f", {context.short_model(member.model, 40)}"
            left = member.use.total - sum(count for _, count in found)
            return head, found, f"{human(left)}{' more' * bool(found)} on days told by their sums: their session files are gone." if left > member.use.total / 200 else ""
        if self.hour is not None:
            found = [(s, s.hours[self.hour]) for s in use.sessions.values() if s.hours.get(self.hour)]
            total = sum(row.hours.get(self.hour, 0) for row in self.rows if not row.small)
            head = f"{self._hour_words(self.hour)}: {human(total)} tokens"
        elif self.day >= 0:
            i = self.day
            found = [(s, s.days[i]) for s in use.sessions.values() if s.days.get(i)]
            head = f"{human(use.daily[i])} tokens" if use.daily[i] else f"Nothing on {use.date(i):%A %d %b}"
            if use.day_seconds[i]:
                head += f", {duration(use.day_seconds[i])} at work"
            if use.day_sessions[i]:
                head += f", {some(use.day_sessions[i], 'session')}"
            left = use.daily[i] - sum(count for _, count in found)
            if left > use.daily[i] / 200:
                return head, sorted(found, key=lambda one: (bool(one[0].team), -one[1])), (
                    f"{human(left)} more by sessions whose files are gone" if found else "")
        else:
            return "", [], ""
        # what no team did first: a team's part is in its lane already
        return head, sorted(found, key=lambda one: (bool(one[0].team), -one[1])), ""

    def _detail(self, p: QPainter, use: PeriodUse, lefts: list[float], top: float) -> None:
        head, found, none = self._done()
        if not head:
            return
        y = top + 12
        if self.member is None and self.hour is None and not found and use.daily[self.day]:
            self._older(p, use, lefts, y, head)
            return
        fit = max(1, int((self._foot() - 24 - y) // LINE_) - bool(none and found))
        shown = found if len(found) <= fit else found[:max(1, fit - 1)]
        lines = []
        for session, count in shown:
            team = use.team(session.team) if session.team else None
            title = f"{team.name}, {session.member}" if team else plain(session.title)
            rest = f"{session.project}, {human(count)}" if not team or team.name != session.project else human(count)
            lines.append((session, count, team, title, rest))
        room = min(700.0, max(wide(head, 13), wide(none, 13),
                              *(wide(title, 13) + wide(rest, 13) + 14 for *_, title, rest in lines)))
        x = clamp_to(lefts[self.day] + 12 if self.day >= 0 and self.member is None else float(SIDE + 34),
                     SIDE, self.width() - SIDE - room)
        say(p, x, y, head, 13, INK, room=self.width() - SIDE - x)
        if none and not found:
            say(p, x, y + LINE_, none, 13, DIM)
        for session, count, team, title, rest in lines:
            y += LINE_
            on = self.at == ("session", session.id) or self.over is not None and self.over.kind == "session" and self.over.what == session.id
            if on:
                p.fillRect(QRectF(x - 6, y - 14, room + 12, LINE_ - 1), tinted("#ffffff", 14))
            end = say(p, x, y, title, 13, self.tints.get(team.name, SOFT) if team else INK if on else SOFT,
                      room=max(120.0, self.width() - SIDE + 8 - x - wide(rest, 13) - 8))
            end = say(p, end + 8, y, rest, 13, DIM)
            self.spots.append(Spot(QRectF(x - 6, y - 14, end - x + 12, LINE_), "session", session.id,
                                   lambda s=session, n=count: self._session_said(s, n)))
        if none and found:
            say(p, x, y + LINE_ * (1 + (len(shown) < len(found))), none, 13, QUIET)
        if len(shown) < len(found):
            left = found[len(shown):]
            say(p, x, y + LINE_, f"and {len(left)} more, {human(sum(n for _, n in left))}", 13, QUIET)

    def _older(self, p: QPainter, use: PeriodUse, lefts: list[float], y: float, head: str) -> None:
        """A day whose session files are gone: its projects, then its models and tools, as far as they were kept."""
        day = use.by_day[self.day]
        names = {lane.key: lane.name for lane in use.project_lanes}
        most = sorted(((key, spent.total) for key, spent in day.projects.items() if key and spent.total), key=lambda one: -one[1])
        models = [f"{context.short_model(name, 24)} {percent(spent.total, day.use.total)}" for name, spent in
                  sorted(day.models.items(), key=lambda one: -one[1].total) if spent.total >= day.use.total / 200][:3]
        tools = [f"{name} {calls:,}" for name, calls in sorted(day.tools.items(), key=lambda one: -one[1])[:3]]
        last = ", ".join(models + tools)
        if not most:
            last = f"{last}. Which projects is not known." if last else "Only this sum was kept."
        room = 460.0
        x = clamp_to(lefts[self.day] + 12, SIDE, self.width() - SIDE - max(room, wide(head, 13), wide(last, 13)))
        say(p, x, y, head, 13, INK, room=self.width() - SIDE - x)
        fit = max(1, int((self._foot() - 24 - y) // LINE_) - 1)
        shown = most if len(most) <= 2 * fit else most[: 2 * fit - 1]
        for n, (key, count) in enumerate(shown):  # two beside each other: there is room for few lines
            at, line = x + n % 2 * room / 2, y + LINE_ * (1 + n // 2)
            on = self.over is not None and self.over.kind == "project" and self.over.what == key
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.hues.get(key, OWN)))
            p.drawEllipse(QPointF(at + 4, line - 4.5), 3.5, 3.5)
            end = say(p, at + 14, line, names.get(key, "?"), 13, INK if on else SOFT, room=room / 2 - 80)
            end = say(p, end + 7, line, human(count), 13, DIM)
            self.spots.append(Spot(QRectF(at - 4, line - 14, end - at + 8, LINE_), "project", key, lambda key=key, count=count: (
                f"{names.get(key, '?')}: {count:,} tokens on this day\nClick: this project alone")))
        if len(shown) < len(most):
            n, left = len(shown), most[len(shown):]
            say(p, x + n % 2 * room / 2 + 14, y + LINE_ * (1 + n // 2), f"and {len(left)} more, {human(sum(c for _, c in left))}", 13, QUIET)
        lines = math.ceil((len(shown) + (len(shown) < len(most))) / 2)
        say(p, x, y + LINE_ * (1 + lines), last, 13, DIM)

    def _session_said(self, session: SessionUse, count: int) -> str:
        model = context.short_model(session.model, 40) if session.model else ""
        return "\n".join((cut(plain(session.title), 420), f"{count:,} tokens here, {session.use.total:,} in the period",
                          ", ".join(filter(None, (f"{duration(session.seconds)} at work", clis.label(session.cli), model))),
                          "Click: shown in the list" if session.known else "In no list any more"))

    def _closing(self, p: QPainter, use: PeriodUse) -> None:
        """What it was done with, what is worth remembering, where."""
        foot, end = self._foot(), self.width() - SIDE
        hair(p, SIDE, foot - 20, end, foot - 20, LANE)
        whole = use.total.total
        rows: list[tuple[str, str, str, object, Callable[[], str]]] = []
        for name, count in use.models[:3 if len(use.clis) < 2 else 2]:
            rows.append((context.short_model(name, 24), percent(count, whole), "model", name, lambda name=name, count=count: (
                f"{name}\n{count:,} tokens" + ("\nAll of them: " + ", ".join(f"{context.short_model(m, 24)} {percent(n, whole)}" for m, n in use.models[:8]) if len(use.models) > 2 else ""))))
        if len(use.clis) > 1:
            known = sum(count for _, count in use.clis)
            for name, count in use.clis[:3]:
                rows.append((clis.label(name), percent(count, known), "model", name,
                             lambda name=name, count=count: f"{clis.label(name)}: {count:,} tokens\nThe days told by the history keep no CLI."
                             if use.nameless else f"{clis.label(name)}: {count:,} tokens"))
        calls = sum(count for _, count in use.tools)
        for name, count in use.tools[:3 if len(use.clis) < 2 else 1]:
            rows.append((name, f"{count:,}", "model", name,
                         lambda name=name, count=count: f"{name}: {count:,} of {calls:,} calls. All of them: the Tools tab"))
        told = {what: (much, which) for what, much, which in use.records}
        for what, name in (("Days in a row", "days in a row"), ("Busiest hour", "busiest hour"), ("Longest session", "longest session")):
            if what in told:
                much, which = told[what]
                rows.append((name, much, "model", what, lambda what=what, much=much, which=which: f"{what}: {much}\n{which}"))
        x = float(SIDE)
        for name, figure, kind, what, said in rows:
            long = wide(name) + 6 + wide(figure)
            if x + long > end:
                break
            start = x
            x = say(p, x, foot, name, 13, SOFT)
            x = say(p, x + 6, foot, figure, 13, INK)
            self.spots.append(Spot(QRectF(start, foot - 15, x - start, 21), kind, what, said))
            x += 18
        x, shown = float(SIDE), 0
        for key, name, spent in use.projects:
            figure = human(spent.total)
            long = wide(name) + 6 + wide(figure)
            if x + long > end - (wide("and 99 more projects") if shown + 1 < len(use.projects) else 0):
                break
            on = self.over is not None and self.over.kind == "project" and self.over.what == key
            start = x
            x = say(p, x, foot + 24, name, 13, INK if on else SOFT)
            if on:
                hair(p, start, foot + 27.5, x, foot + 27.5, DIM)
            x = say(p, x + 6, foot + 24, figure, 13, INK)
            self.spots.append(Spot(QRectF(start, foot + 9, x - start, 21), "project", key, lambda name=name, spent=spent: (
                f"{name}: {spent.total:,} tokens, {percent(spent.total, whole)}\nClick: this project alone")))
            x += 18
            shown += 1
        if shown < len(use.projects):
            say(p, x, foot + 24, f"and {some(len(use.projects) - shown, 'more project')}", 13, DIM)
        words = self._since()
        if words:
            say(p, SIDE, foot + 46, words, 12, DIM, room=end - SIDE)

    # --- the pointer ---------------------------------------------------------------------------------

    def spot_at(self, at: QPointF) -> Spot | None:
        """The topmost thing there: what was drawn last."""
        return next((s for s in reversed(self.spots) if s.box.contains(at)), None)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.hover(event.position(), event.globalPosition().toPoint())

    def hover(self, at: QPointF, screen: QPoint) -> None:
        spot = self.spot_at(at)
        was, self.over = self.over, spot
        if spot is None:
            QToolTip.hideText()
        elif was is None or (was.kind, was.what) != (spot.kind, spot.what) or was.box != spot.box:
            words = escape(spot.said()).replace("\n", "<br>")  # a title with a tag in it is words, not HTML
            QToolTip.showText(screen + QPoint(14, 18), f"<p style='white-space:pre'>{words}</p>", self)
        day = self.day_at(at.x()) if spot is not None and spot.kind in ("day", "hour") else -1
        if day >= 0 and day != self.day and not self.kept:
            if day != self._next or not self._dwell.isActive():
                self._next = day
                self._dwell.start()
        else:
            self._dwell.stop()
        acts = spot is not None and spot.kind in ("row", "day", "hour", "session", "project")
        self.setCursor(Qt.CursorShape.PointingHandCursor if acts else Qt.CursorShape.ArrowCursor)
        if (was and (was.kind, was.what)) != (spot and (spot.kind, spot.what)):
            self.update()

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self._dwell.stop()
        self.over = None
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        spot = self.spot_at(event.position())
        if spot is not None:
            self.act(spot.kind, spot.what)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._most():
            self.scroll_by(-event.angleDelta().y() / 120 * 48)
            event.accept()
        else:
            event.ignore()

    def scroll_by(self, by: float) -> None:
        self.scrolled = clamp_to(self.scrolled + by, 0, self._most())
        self.update()

    def act(self, kind: str, what) -> None:
        """A click, or Enter on what the keys are on."""
        if kind == "day":
            again = self.kept and what == self.day and self.hour is None and self.member is None
            self.member = self.hour = None
            self.open_day(what, kept=not again)
        elif kind == "hour":
            self.member = None
            self.open_day(what // 24, kept=True)
            self.hour = None if self.hour == what else what
        elif kind == "row":
            row = next((r for r in self.rows if r.id == what), None)
            if row is not None and row.kind == "team":
                self._untouched = False
                self.opened ^= {row.team.key}
                if self.member and self.member[0] == row.team.key:
                    self.member = None
                self._lay_out()
            elif row is not None and row.kind in ("member", "own", "project", "minor"):
                key = (row.owner, row.member.name)
                self.member = None if self.member == key else key
            elif row is not None and row.kind == "others":
                self.others = not self.others
                self._lay_out()
        elif kind == "session":
            session = self.use.sessions.get(what)
            if session is not None and session.known:
                self.picked_session.emit(what)
        elif kind == "project":
            self.picked_project.emit(what)
        self.update()

    # --- the keys ------------------------------------------------------------------------------------

    def take_key(self, event: QKeyEvent) -> bool:
        """Left and right a day, up and down the lanes and then the sessions under them, Enter picks, Esc goes back
        a step. False: not this page's (Esc with nothing to go back from closes the window)."""
        key = event.key()
        if self.use is None or event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            return False
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            step = 1 if key == Qt.Key.Key_Right else -1
            self.member = None
            self.open_day(int(clamp_to(self.day + step if self.day >= 0 else 0, self.start, self.use.days - 1)), kept=True)
        elif key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            self.member = None
            self.open_day(self.start if key == Qt.Key.Key_Home else self.use.days - 1, kept=True)
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._go(1 if key == Qt.Key.Key_Down else -1)
        elif key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            self.scroll_by((1 if key == Qt.Key.Key_PageDown else -1) * max(self._room() - 40, 60))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.at is not None:
                self.act(*self.at)
        elif key == Qt.Key.Key_Escape:
            return self._back()
        else:
            return False
        return True

    def _go(self, step: int) -> None:
        places: list[tuple[str, object]] = [("row", row.id) for row in self.rows]
        places += [("session", s.what) for s in self.spots if s.kind == "session"]
        if not places:
            return
        at = places.index(self.at) + step if self.at in places else 0 if step > 0 else len(places) - 1
        self.at = places[int(clamp_to(at, 0, len(places) - 1))]
        row = next((r for r in self.rows if ("row", r.id) == self.at), None)
        if row is not None:  # brought into view
            room = max(self._room(), 60)
            self.scrolled = clamp_to(clamp_to(self.scrolled, row.y + row.tall - room, row.y - 4), 0, self._most())
        self.update()

    def _back(self) -> bool:
        if self.hour is not None:
            self.hour = None
        elif self.member is not None:
            self.member = None
        elif self.at is not None:
            self.at = None
        elif self.kept:
            self.kept = False
        else:
            return False
        self.update()
        return True


# --- words and numbers ------------------------------------------------------------------------------------

def plain(title: str) -> str:
    """A title on one line."""
    return " ".join(title.split())


def clamp_to(value: float, least: float, most: float) -> float:
    return max(least, min(value, most)) if most >= least else least


def percent(part: float, whole: float) -> str:
    if not part or not whole:
        return "0%"
    share = 100 * part / whole
    return "<1%" if share < 0.5 else f"{share:.0f}%"


def hours_of(seconds: float) -> str:
    return f"{seconds / 3600:.0f}h" if seconds >= 1800 else f"{seconds / 60:.0f}m"


def some(count: int, what: str) -> str:
    return f"{count:,} {what}{'s' * (count != 1)}"
