"""When tabmancer Wrapped comes: the day of the week you chose for it, the month with every fourth week, which show
tells it, and what of it you have watched already. No UI.

The week told is the seven days before your day (Friday, until you choose: Friday to Thursday). The weeks count from the
first one after you chose, and with every fourth the last four come as a month too. The shows take turns week after week;
a month has another than its week's. What was shown is kept (wrapped-seen.json), so a week watched again is the same show."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import NamedTuple

from .config import merge_json, read_json
from .wrapstory import DAYS, LONG, MONTH, SHOWS, WEEK, finished, turn

FRIDAY, HOUR = 4, 12  # until you choose; it is said from noon on
UNASKED = 3  # days it is said in while no day was chosen: that day and the weekend
WEEKS = 4  # of a month
SEEN = "wrapped-seen.json"  # {"week": {its last day: {"show": key, "seen": the day it was watched}}, "month": ...}
KEEP = 60  # of each


class Days(NamedTuple):
    day: int = FRIDAY  # 0: Monday
    since: date | None = None  # when it was chosen; None: not yet
    before: date | None = None  # the last day of the week that was the finished one then


def _date(words: object) -> date | None:
    try:
        return date.fromisoformat(words) if isinstance(words, str) else None
    except ValueError:
        return None


def days() -> Days:
    saved = read_json("config.json")
    saved = saved if isinstance(saved, dict) else {}
    day = saved.get("wrapped_day")
    if not isinstance(day, int) or isinstance(day, bool) or not 0 <= day <= 6:
        return Days()
    return Days(day, _date(saved.get("wrapped_since")), _date(saved.get("wrapped_before")))


def asked() -> bool:
    """Whether you were asked for the day, or said that you want none of it."""
    saved = read_json("config.json")
    return isinstance(saved, dict) and ("wrapped_day" in saved or saved.get("wrapped") is False)


def choose(day: int, today: date) -> bool:
    """Your day from now on, its first one today or after. The same one again changes nothing but that you want it. False:
    it could not be kept."""
    was = days()
    if was.since is not None and was.day == day:
        return merge_json("config.json", wrapped=True)
    return merge_json("config.json", wrapped=True, wrapped_day=day, wrapped_since=today.isoformat(),
                      wrapped_before=last(today, was).isoformat())


def last(today: date, chosen: Days | None = None) -> date:
    """The last day of the week that is told now: from your day on till the next one it stays the same."""
    chosen = days() if chosen is None else chosen
    ended = finished(today, chosen.day)
    if chosen.since is not None and ended < chosen.since - timedelta(days=1):  # your first day is still to come
        return min(chosen.before, today - timedelta(days=1)) if chosen.before is not None else ended
    return ended


def following(today: date) -> date:
    """The day the next one comes."""
    chosen = days()
    now = last(today, chosen)
    return next(day for day in (today + timedelta(days=k) for k in range(1, 15)) if last(day, chosen) != now)


def coming(today: date) -> date:
    """The first day of yours from today on that brings a new one: today itself, where that is one."""
    ended = last(today)
    new = today.weekday() == days().day and ended + timedelta(days=1) == today and seen(ended) is None
    return today if new else following(today)


def number(ended: date) -> int:
    """The how many-eth week since you chose the day ended then; 0: one before that, or none was chosen."""
    chosen = days()
    if chosen.since is None:
        return 0
    first = chosen.since + timedelta(days=(chosen.day - chosen.since.weekday()) % 7)
    return max(0, (ended + timedelta(days=1) - first).days // 7 + 1)


def month_full(ended: date) -> bool:
    """Whether a month comes with the week that ended then."""
    return (count := number(ended)) > 0 and count % WEEKS == 0


# --- when to say so ---------------------------------------------------------------------------------------------


def due(now: datetime) -> bool:
    """From noon of your day on, once a week, till it was said."""
    today = now.date()
    chosen = days()
    ended = last(today, chosen)
    came = (today - ended).days - 1  # days ago
    if came < 0 or (came == 0 and now.hour < HOUR):
        return False
    if not fresh(today):  # W was quicker
        return False
    if chosen.since is None and came >= UNASKED or chosen.since is not None and ended < chosen.since - timedelta(days=1):
        return False
    saved = read_json("config.json")
    told = saved.get("wrapped_told") if isinstance(saved, dict) else None
    year, week, _ = (ended + timedelta(days=1)).isocalendar()
    return told not in (ended.isoformat(), f"{year}-W{week:02d}")  # versions up to 0.4 kept the week's number


def told(now: datetime) -> bool:
    """False: it could not be kept."""
    return merge_json("config.json", wrapped_told=last(now.date()).isoformat())


# --- what was shown, and what is new ----------------------------------------------------------------------------


def _rows(period: str) -> dict[date, dict]:
    saved = read_json(SEEN)
    rows = saved.get(period) if isinstance(saved, dict) else None
    return {day: row for words, row in (rows if isinstance(rows, dict) else {}).items()
            if (day := _date(words)) is not None and isinstance(row, dict)}


def _keep(period: str, ended: date, **what: str) -> bool:
    rows = _rows(period)
    rows[ended] = rows.get(ended, {}) | what
    return merge_json(SEEN, **{period: {day.isoformat(): rows[day] for day in sorted(rows)[-KEEP:]}})


def show_of(ended: date, period: str = WEEK) -> str:
    """The show that tells it: the one it was shown in, else the next in turn."""
    rows = _rows(period)
    if (key := rows.get(ended, {}).get("show")) in SHOWS:
        return key
    if period == MONTH:
        return SHOWS[(SHOWS.index(show_of(ended)) + len(SHOWS) // 2) % len(SHOWS)]
    before = [rows[day]["show"] for day in sorted(rows) if day < ended and rows[day].get("show") in SHOWS]
    return SHOWS[(SHOWS.index(before[-1]) + 1) % len(SHOWS)] if before else turn(ended)


def shown(ended: date, period: str, show: str) -> bool:
    """It was shown so: from now on it always is."""
    return _keep(period, ended, show=show)


def watched(ended: date, period: str, today: date) -> bool:
    """You have seen it, for the first time or again."""
    return _rows(period).get(ended, {}).get("seen") is not None or _keep(period, ended, seen=today.isoformat())


def seen(ended: date, period: str = WEEK) -> date | None:
    """When you watched it."""
    return _date(_rows(period).get(ended, {}).get("seen"))


def fresh(today: date) -> list[str]:
    """What is new: the week, the month, both or nothing."""
    ended = last(today)
    return [period for period in (WEEK, MONTH) if (period == WEEK or month_full(ended)) and seen(ended, period) is None]


def last_month(today: date) -> date | None:
    """The last day of the newest month you have watched."""
    return max((day for day, row in _rows(MONTH).items() if row.get("seen") and day < today), default=None)


# --- in words ---------------------------------------------------------------------------------------------------


def on(day: date, today: date) -> str:
    """today, yesterday, on Friday, on Friday, 2 January"""
    away = (day - today).days
    if away in (-1, 0, 1):
        return ("yesterday", "today", "tomorrow")[away + 1]
    far = f", {day.day} {LONG[day.month - 1]}" if away > 0 or away < -6 else ""
    return f"on {DAYS[day.weekday()]}{far}"


def nothing_new(today: date) -> tuple[str, str]:
    """When all of it was watched: that, and when the next one comes."""
    when = seen(last(today))
    return "No new Wrapped", (f"You watched your week {on(when, today)}. " if when else "") + f"The next one comes {on(following(today), today)}."
