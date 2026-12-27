"""When tabmancer Wrapped comes (wrapdays): your day of the week, every fourth week the month, whose turn a show is, what
is new and what was watched, and the words for it."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from itertools import pairwise

import pytest

from tabmancer import wrapdays, wrapped, wrapstory
from tabmancer.config import merge_json, read_json
from tabmancer.wrapstory import MONTH, SHOWS, WEEK

real_due, real_asked = wrapped.due, wrapdays.asked  # the tests' own setup turns them off
FRIDAY = date(2026, 12, 25)


def at(day: date, hour: int = 13) -> datetime:
    return datetime(day.year, day.month, day.day, hour)


@pytest.mark.parametrize("day", range(7))
def test_the_week_told_is_the_seven_days_before_your_day(day):
    for k in range(14):
        today = FRIDAY + timedelta(days=k)
        ended = wrapstory.finished(today, day)
        assert (ended + timedelta(days=1)).weekday() == day and 1 <= (today - ended).days <= 7


@pytest.mark.parametrize("day", range(7))
def test_every_week_from_your_first_day_on_is_told_once(day):
    chosen = date(2026, 12, 27)
    assert wrapdays.choose(day, chosen)
    first = chosen + timedelta(days=(day - chosen.weekday()) % 7)
    said = []
    for k in range(70):
        today = chosen + timedelta(days=k)
        assert not wrapdays.due(at(today, 9)) or today.weekday() != day  # from noon on
        if wrapdays.due(at(today)):
            said.append(today)
            assert wrapdays.told(at(today))
            assert not wrapdays.due(at(today, 23))
    assert said == [first + timedelta(days=7 * k) for k in range(len(said))] and len(said) >= 9


def test_it_is_said_the_first_time_after_your_day_where_nothing_was_open_then():
    wrapdays.choose(0, date(2026, 12, 21))
    assert wrapdays.due(at(date(2026, 12, 21))) and wrapdays.due(at(date(2026, 12, 27), 1))  # the Sunday after
    wrapdays.told(at(date(2026, 12, 27), 1))
    assert not wrapdays.due(at(date(2026, 12, 27))) and wrapdays.due(at(date(2026, 12, 28)))


def test_until_you_choose_it_is_friday_and_the_weekend_after():
    assert wrapdays.days().day == wrapdays.FRIDAY
    assert [wrapdays.due(at(FRIDAY + timedelta(days=k))) for k in range(-1, 5)] == [False, True, True, True, False, False]
    merge_json("config.json", wrapped_told="2026-W52")  # as an older version kept it
    assert not wrapdays.due(at(FRIDAY)) and wrapdays.due(at(FRIDAY + timedelta(days=7)))


@pytest.mark.parametrize("kept", [7, -1, "friday", None, True, 2.0])
def test_a_day_that_is_none_is_friday(kept):
    merge_json("config.json", wrapped_day=kept)
    assert wrapdays.days() == wrapdays.Days()


def test_you_are_asked_once(monkeypatch):
    monkeypatch.setattr(wrapdays, "asked", real_asked)
    assert not wrapdays.asked()
    wrapdays.choose(2, FRIDAY)
    assert wrapdays.asked()


def test_who_wants_none_of_it_is_not_asked_and_choosing_a_day_turns_it_on(monkeypatch):
    monkeypatch.setattr(wrapped, "due", real_due)
    wrapped.set_enabled(False)
    assert real_asked() and not wrapped.due(at(FRIDAY))
    wrapdays.choose(4, FRIDAY)
    assert wrapped.enabled() and wrapped.due(at(FRIDAY))


def test_another_day_leaves_the_week_as_it_is_till_that_day_comes():
    assert wrapdays.last(FRIDAY) == date(2026, 12, 24)
    wrapdays.choose(1, FRIDAY)  # Tuesday the 29th
    assert [wrapdays.last(FRIDAY + timedelta(days=k)).day for k in range(6)] == [24, 24, 24, 24, 28, 28]
    assert wrapdays.following(FRIDAY) == date(2026, 12, 29) and wrapdays.following(date(2026, 12, 29)) == date(2027, 1, 5)


def test_the_month_comes_with_every_fourth_week_from_the_day_you_chose():
    wrapdays.choose(6, date(2026, 12, 27))  # that very Sunday
    ends = [date(2026, 12, 26) + timedelta(days=7 * k) for k in range(-1, 9)]
    assert [wrapdays.number(end) for end in ends] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert [wrapdays.month_full(end) for end in ends] == [False, False, False, False, True, False, False, False, True, False]
    kept = read_json("config.json")
    wrapdays.choose(6, date(2027, 1, 10))  # the same day again: the count goes on
    assert read_json("config.json") == kept
    wrapdays.choose(5, date(2027, 1, 10))  # another day: it goes on all the same
    assert [wrapdays.number(date(2027, 1, 9) + timedelta(days=k)) for k in (-7, 0, 6, 13)] == [2, 3, 4, 5]
    assert wrapdays.month_full(date(2027, 1, 15))


@pytest.mark.parametrize("old", range(7))
def test_another_day_tells_no_days_twice_over_and_no_month_late(monkeypatch, old):
    """Every new day, chosen on each day of a week: from one week told to the next at least 4 days, at most 12 (your new day
    had just gone by), and the month with every fourth of them."""
    start = date(2026, 11, 2)
    files: dict[str, dict] = {}  # kept in memory: some ten thousand days are walked
    monkeypatch.setattr(wrapdays, "read_json", files.get)
    monkeypatch.setattr(wrapdays, "merge_json", lambda name, **keys: files.setdefault(name, {}).update(keys) is None)
    for new in range(7):
        for k in range(7):
            files.clear()
            assert wrapdays.choose(old, start)
            told, months, change, watch = [], [], start + timedelta(days=14 + k), (new + k) % 2
            for n in range(48):
                today = start + timedelta(days=n)
                if wrapdays.due(at(today)):
                    told.append(wrapdays.last(today))
                    months.append(MONTH in wrapdays.fresh(today))
                    for period in wrapdays.fresh(today) if watch else ():
                        wrapdays.watched(told[-1], period, today)
                    wrapdays.told(at(today))
                if today == change:
                    wrapdays.choose(new, today)
            apart = [(b - a).days for a, b in pairwise(told)]
            assert min(apart) >= wrapdays.CLEAR and max(apart) <= 12, (old, new, k, apart)
            assert months == [(n + 1) % 4 == 0 for n in range(len(told))], (old, new, k, months)


def test_the_next_one_comes_on_the_day_it_was_said_to():
    """Friday morning, before the week was told, Saturday is chosen: it comes tomorrow, and Friday's does not go before it."""
    wrapdays.choose(4, FRIDAY - timedelta(days=7))
    wrapdays.choose(5, FRIDAY)
    tomorrow = wrapdays.coming(FRIDAY)
    assert tomorrow == FRIDAY + timedelta(days=1)
    assert not wrapdays.due(at(FRIDAY)) and wrapdays.due(at(tomorrow)) and wrapdays.last(tomorrow) == FRIDAY
    assert wrapdays.number(FRIDAY) == 2


def test_a_day_chosen_while_the_clock_was_ahead_is_as_good_as_none():
    wrapdays.choose(2, date(2027, 12, 25))
    ends = {wrapdays.last(FRIDAY + timedelta(days=k)) for k in range(14)}
    assert len(ends) == 3 and all(end.weekday() == 1 for end in ends)
    assert wrapdays.choose(2, FRIDAY) and wrapdays.days().since == FRIDAY  # chosen again, it counts from now


def test_the_shows_take_turns_and_a_week_keeps_its_own():
    end = date(2026, 12, 24)
    first = wrapdays.show_of(end)
    told = []
    for k in range(2 * len(SHOWS)):
        day = end + timedelta(days=7 * k)
        told.append(wrapdays.show_of(day))
        wrapdays.shown(day, WEEK, told[-1])
        assert wrapdays.show_of(day, MONTH) != told[-1]
    assert told[0] == first and sorted(told[:len(SHOWS)]) == sorted(SHOWS) and told[:len(SHOWS)] == told[len(SHOWS):]
    assert [wrapdays.show_of(end + timedelta(days=7 * k)) for k in range(len(told))] == told
    missed = end + timedelta(days=7 * (len(told) + 3))  # weeks nobody looked: the next in turn all the same
    assert wrapdays.show_of(missed) == told[0]


def test_what_is_new_and_what_was_watched():
    wrapdays.choose(4, date(2026, 11, 28))
    end = date(2026, 12, 24)
    assert wrapdays.fresh(FRIDAY) == [WEEK, MONTH] and wrapdays.last_month(FRIDAY) is None
    wrapdays.watched(end, WEEK, FRIDAY)
    assert wrapdays.fresh(FRIDAY) == [MONTH] and wrapdays.due(at(FRIDAY))
    wrapdays.watched(end, MONTH, FRIDAY)
    assert wrapdays.fresh(FRIDAY) == [] and wrapdays.last_month(FRIDAY) == end
    assert not wrapdays.due(at(FRIDAY))  # W was quicker than the note
    wrapdays.watched(end, WEEK, FRIDAY + timedelta(days=2))
    assert wrapdays.seen(end) == FRIDAY  # the first time counts


def test_a_kept_file_that_is_odd_is_as_good_as_none():
    for odd in ({"week": 3}, {"week": {"nonsense": {}, "2026-12-24": 5}}, {"week": {"2026-12-24": {"show": "none", "seen": 4}}}):
        merge_json(wrapdays.SEEN, **odd)
        assert wrapdays.fresh(FRIDAY) == [WEEK] and wrapdays.show_of(date(2026, 12, 24)) in SHOWS


def test_the_words_when_nothing_is_new():
    wrapdays.watched(date(2026, 12, 24), WEEK, FRIDAY)
    said = [wrapdays.nothing_new(FRIDAY + timedelta(days=k))[1] for k in (0, 1, 2, 6)]
    assert said == [
        "You watched your week today. The next one comes on Friday, 1 January.",
        "You watched your week yesterday. The next one comes on Friday, 1 January.",
        "You watched your week on Friday. The next one comes on Friday, 1 January.",
        "You watched your week on Friday. The next one comes tomorrow."]


def test_the_day_that_comes_first_for_a_new_choice():
    wrapdays.choose(6, date(2026, 12, 27))
    assert wrapdays.coming(date(2026, 12, 27)) == date(2026, 12, 27)
    wrapdays.choose(3, date(2026, 12, 27))
    assert wrapdays.coming(date(2026, 12, 27)) == date(2026, 12, 31)
