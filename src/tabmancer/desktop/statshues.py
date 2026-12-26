"""Which colour a thing has on the stats' pages of words and charts (stats.py draws them): a colour is a project,
the same on Tokens, Hours and Report, on the Timeline and in Space.

In Space a project wears its team's tint, or, with lone sessions alone, its own (space_tint). Bars wear the same hue
a step deeper (FILLS): touching each other, two of Space's could not be told apart. As many projects have a colour as
there are fills, those with the most tokens; the rest of a bar is grey, as is what nobody kept a project of. Kinds of
tokens are one blue, the brighter the more such a token costs."""

from __future__ import annotations

import functools
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import clis
from ..sessions import Session, folder_key
from ..stats import folder_of, project_name
from ..statstext import TOP
from ..teamstats import PeriodUse
from ..tokens import Report
from . import look
from .graphspace import LONE_TINTS, PICKED_TINTS, TINTS

# Checked side by side in this order: clear of the ground, and told apart by the colour-blind too.
FILLS = dict(zip(PICKED_TINTS, ("#38a899", "#9880e6", "#8aab3f", "#cf74b4", "#bd9530", "#5b93dc",
                                "#e2d02e", "#a5f3d6", "#cfc0f8", "#b23fc0", "#5f7a3c", "#f2a9b4"), strict=True))
NEAR = dict(zip(LONE_TINTS, (TINTS[3], TINTS[5], TINTS[1], TINTS[0], TINTS[4], TINTS[3]), strict=True))  # a lone project's
OTHERS = "#5a5f6a"  # the small ones together, and what has no project
SHOWN = len(TINTS)
KINDS = {"Cache reads": "#254f8d", "Fresh input": "#2370cd", "Cache writes": "#4a9af0", "Output": "#c4dffc",
         "Not split": OTHERS}
TRACK = "#141418"  # what a bar runs on
STEPS = (0.0, 0.12, 0.30, 0.52, 0.76)  # an hour's share of the busiest one, from here on each a step stronger
STRONG = (0.30, 0.44, 0.60, 0.80, 1.0)


def step_of(share: float) -> int:
    """Which step a share of the busiest hour is; -1: nothing."""
    return max((i for i, least in enumerate(STEPS) if share > least), default=-1)


def space_tint(name: str) -> str:
    """The hue Space gives lone sessions of a project, as near as the fills have it."""
    return NEAR[LONE_TINTS[zlib.crc32(name.encode("utf-8", "replace")) % len(LONE_TINTS)]]


def project_tints(use: PeriodUse, teams: Mapping[str, str], known: dict[str, str]) -> dict[str, str]:
    """folder key -> one of TINTS, for the projects with the most tokens: what it had already in this window
    (`known`, which learns the new ones), else its biggest team's in Space (`teams`: name -> tint), else as its lone
    sessions have it there, else a free one. No two of a period share one, but the folders of one name (moved, or
    cloned twice) do: they are one project to whoever reads the page."""
    return tints_of([(lane.key, lane.name, lane.use.total) for lane in use.project_lanes],
                    [(team.name, team.folder, team.use.total) for team in use.teams], teams, known)


def tints_of(projects: Iterable[tuple[str, str, int]], crews: Iterable[tuple[str, str, int]], teams: Mapping[str, str],
             known: dict[str, str]) -> dict[str, str]:
    """project_tints, of (folder key, name, tokens) a project and (name, folder, tokens) a team."""
    named: dict[str, list[str]] = {}
    much: Counter[str] = Counter()
    for key, name, total in projects:
        if key and total:
            named.setdefault(name, []).append(key)
        much[name] += total
    shown = sorted(named, key=lambda name: -much[name])[:SHOWN]
    whose: dict[str, str] = {}
    for team, folder, _ in sorted(crews, key=lambda crew: crew[2]):  # the biggest last
        if teams.get(team) in FILLS:
            whose[folder_key(folder)] = teams[team]
    out: dict[str, str] = {}
    for of in (known, whose):
        for name in shown:
            tint = next((of[key] for key in named[name] if key in of), "")
            if tint and name not in out and tint not in out.values():
                out[name] = tint
    for name in shown:
        if name not in out and space_tint(name) not in out.values():
            out[name] = space_tint(name)
    for name in shown:
        if name not in out:
            out[name] = next(t for t in TINTS if t not in out.values())
    tints = {key: out[name] for name in shown for key in named[name]}
    known.update(tints)
    return tints


Parts = list[tuple[str, float]]  # what a bar is made of: (colour, how much)


@dataclass
class Week:
    """The last days by project, for the Tokens panel (rail.py), in the pages' colours."""

    days: list[list[tuple[str, str, int]]]  # a day's parts: (colour, project, tokens), the week's biggest first, the
    # others together last, as OTHERS_WORDS
    hues: dict[str, str]  # folder key -> its colour; not here: one of the others


OTHERS_WORDS = "other projects"


def week_of(report: Report, sessions: Mapping[str, Session], crews: Iterable[tuple[str, str, int]],
            teams: Mapping[str, str], known: dict[str, str], days: int = 7) -> Week:
    """One pass over what the report has counted: nothing is read. crews, teams, known: as tints_of has them."""
    days = min(days, report.days)
    last = report.last.toordinal()
    first = last - days + 1
    keys: dict[str, tuple[str, str]] = {}  # a session -> its project's folder key and name
    whole: Counter[tuple[str, str]] = Counter()
    by_day: list[Counter[str]] = [Counter() for _ in range(days)]

    @functools.cache  # many sessions, few folders
    def place(folder: str) -> tuple[str, str]:
        return folder_key(folder), project_name(folder)

    def add(day: int, where: tuple[str, str], much: int) -> None:
        by_day[day - first][where[0]] += much
        whole[where] += much

    for (sid, day), use in report.cells.items():
        if first <= day <= last:
            if sid not in keys:
                keys[sid] = place(folder_of(sid, report, sessions))
            add(day, keys[sid], use.total)
    for day, kept in report.archive.items():
        if first <= day <= last:
            for folder, (use, *_) in kept.projects.items():
                add(day, place(folder), use.total)
    tints = tints_of(((key, name, much) for (key, name), much in whole.most_common()), crews, teams, known)
    hues = {key: FILLS[tint] for key, tint in tints.items()}
    called = {key: name for key, name in whole}
    out = []
    for amounts, use in zip(by_day, report.daily()[-days:], strict=True):
        own: dict[str, tuple[str, int]] = {}
        for key, hue in hues.items():  # folders of one name are one project
            if amounts[key]:
                own[hue] = called[key], own.get(hue, ("", 0))[1] + amounts[key]
        rest = use.total - sum(much for _, much in own.values())
        out.append([(hue, name, much) for hue, (name, much) in own.items()] + ([(OTHERS, OTHERS_WORDS, rest)] if rest > 0 else []))
    return Week(out, hues)


@dataclass
class Colours:
    """A period's work by project, as the pages colour it."""

    use: PeriodUse
    tints: dict[str, str]  # folder key -> its hue in Space, most tokens first; not here: one of the others
    clis: dict[str, Counter] = field(default_factory=dict)  # a CLI -> tokens by project
    cli_time: dict[str, Counter] = field(default_factory=dict)
    models: dict[str, Counter] = field(default_factory=dict)  # a model's full name -> tokens by project
    week: dict[tuple[int, int], str] = field(default_factory=dict)  # (weekday, hour) -> the project most of it was
    top: list[str] = field(default_factory=list)  # the folders of the sessions with the most tokens, in order
    longest: list[str] = field(default_factory=list)

    def hue(self, key: str) -> str:
        return FILLS.get(self.tints.get(key, ""), OTHERS)

    def parts(self, amounts: Mapping[str, float], total: float) -> Parts:
        """A bar of `total`: the coloured projects in one order everywhere, then in grey the others and the rest."""
        own: dict[str, float] = {}
        for key in self.tints:
            if amounts.get(key):
                own[self.hue(key)] = own.get(self.hue(key), 0.0) + amounts[key]
        rest = total - sum(own.values())
        return [*own.items(), (OTHERS, rest)] if rest > total * 0.002 else list(own.items())

    def _grouped(self, days: Sequence[Mapping[str, float]]) -> list[Mapping[str, float]]:
        """By day, week or month, the newest first: as stats.grouped has its rows."""
        if self.use.days <= 31:
            return list(reversed(days))
        groups: dict[date, Counter] = {}
        for i, amounts in enumerate(days):
            day = self.use.date(i)
            first = day - timedelta(days=day.weekday()) if self.use.days <= 120 else day.replace(day=1)
            groups.setdefault(first, Counter()).update(amounts)
        return [groups[first] for first in sorted(groups, reverse=True)]

    def token_bars(self, totals: Sequence[float]) -> list[Parts]:
        days = [{lane.key: lane.days[i] for lane in self.use.project_lanes if lane.days.get(i)} for i in range(self.use.days)]
        return [self.parts(amounts, total) for amounts, total in zip(self._grouped(days), totals, strict=True)]

    def time_bars(self, totals: Sequence[float]) -> list[Parts]:
        """Projects side by side come to more than the day: each has its share of the day's own time."""
        days = []
        for i, day in enumerate(self.use.day_seconds):
            own = {lane.key: lane.day_seconds[i] for lane in self.use.project_lanes if lane.day_seconds.get(i)}
            over = max(1.0, sum(own.values()) / day) if day else 1.0
            days.append({key: seconds / over for key, seconds in own.items()})
        return [self.parts(amounts, total) for amounts, total in zip(self._grouped(days), totals, strict=True)]

    def split(self, kind: dict[str, Counter], name: str) -> Parts:
        amounts = kind.get(name, Counter())
        return self.parts(amounts, sum(amounts.values())) or [(OTHERS, 1.0)]

    def project_bars(self, chart) -> list[Parts]:
        """BY PROJECT's rows: they are use.projects, in order."""
        return [[(self.hue(key), 1.0)] for key, _, _ in self.use.projects[:len(chart.values)]]

    def cli_bars(self, chart, time: bool = False) -> list[Parts]:
        """BY CLI's rows, told by their labels."""
        by_label = {clis.label(cli): cli for cli in self.clis}
        return [self.split(self.cli_time if time else self.clis, by_label.get(str(name), "")) for name in chart.labels]

    def name(self, key: str) -> str:
        return next((lane.name for lane in self.use.project_lanes if lane.key == key), "")

    def names(self) -> list[tuple[str, str]]:
        """(colour, project) for the line that says which is which; the others last, when there are any."""
        called = {lane.key: lane.name for lane in self.use.project_lanes}
        small = any(lane.use.total and lane.key and lane.key not in self.tints for lane in self.use.project_lanes)
        grey = " or ".join(["others"] * small + ["not kept"] * (self.unplaced > 0))
        return list({self.hue(key): called[key] for key in self.tints}.items()) + ([(OTHERS, grey)] if grey else [])

    @property
    def unplaced(self) -> int:
        """Tokens nobody kept a project of."""
        return sum(lane.use.total for lane in self.use.project_lanes if not lane.key)


def colours_of(report: Report, use: PeriodUse, tints: dict[str, str]) -> Colours:
    """Off the window's thread: it goes through every reply."""
    out = Colours(use, tints)
    models: defaultdict[str, Counter] = defaultdict(Counter)
    folders = {sid: folder_key(one.folder) for sid, one in use.sessions.items()}
    for event in report.window_events():
        models[event.model][folders.get(event.session, "")] += event.use.total
    for day in use.by_day:
        if day.gone and day.gone == day.use.total and len(day.projects) == 1 and not day.lacks & {"projects", "models"}:
            for model, spent in day.models.items():  # a day the history tells, of one project
                models[model][next(iter(day.projects))] += spent.total
    for model, total in use.models:
        models[model][""] += max(0, total - sum(models[model].values()))  # the other kept days': no project told
    out.models = dict(models)
    for sid, one in use.sessions.items():
        out.clis.setdefault(one.cli, Counter())[folders[sid]] += one.use.total
        out.cli_time.setdefault(one.cli, Counter())[folders[sid]] += one.seconds
    slots: defaultdict[tuple[int, int], Counter] = defaultdict(Counter)
    for lane in use.project_lanes:
        for hour, tokens in lane.hours.items():
            slots[use.date(hour // 24).weekday(), hour % 24][lane.key] += tokens
    out.week = {slot: amounts.most_common(1)[0][0] for slot, amounts in slots.items()}
    out.top = [folders.get(sid, "") for sid, _ in sorted(report.per_session().items(), key=lambda i: i[1].total, reverse=True)[:TOP]]
    out.longest = [folders.get(sid, "") for sid, _ in sorted(
        report.activity.session_seconds.items(), key=lambda i: i[1], reverse=True)[:TOP]]
    return out


# --- drawn ------------------------------------------------------------------------------------------------

def draw_parts(p: QPainter, box: QRectF, parts: Parts) -> None:
    """The parts side by side, the bar's ends round, a thin gap between two; none too thin to be seen."""
    total = sum(much for _, much in parts)
    if total <= 0 or box.width() <= 0:
        return
    whole = QPainterPath()
    whole.addRoundedRect(box, box.height() / 2, box.height() / 2)
    p.save()
    p.setClipPath(whole)
    p.setPen(Qt.PenStyle.NoPen)
    x = box.left()
    for i, (colour, much) in enumerate(parts):
        wide = box.width() * much / total
        gap = 1.5 if i < len(parts) - 1 and wide > 3 else 0.0
        p.setBrush(look.qcolor(colour))
        p.drawRect(QRectF(x, box.top(), max(0.8, wide - gap), box.height()))
        x += wide
    p.restore()


class Stack(QWidget):
    """A row's bar in its parts' colours, as long as its value against the largest."""

    def __init__(self, parts: Parts, value: float, peak: float, *, high: int, thick: float) -> None:
        super().__init__()
        self.parts, self.value, self.peak, self.thick = parts, value, peak, thick
        self.setMinimumWidth(96)
        self.setFixedHeight(high)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = (self.height() - self.thick) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(look.qcolor(TRACK))
        p.drawRoundedRect(QRectF(0, top, self.width(), self.thick), self.thick / 2, self.thick / 2)
        if self.value > 0 and self.peak > 0:
            draw_parts(p, QRectF(0, top, max(self.thick, self.value / self.peak * self.width()), self.thick), self.parts)
        p.end()
