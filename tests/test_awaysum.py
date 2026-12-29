"""The "while you were away" summary (awaysum.py) over the made-up mornings (awayworld.py): the files are read by
the dashboard's own store, and what is said of them is checked against what there is to say."""

from __future__ import annotations

from datetime import datetime
from itertools import pairwise

import awayworld
import pytest

from tabmancer.lasthour import Reader
from tabmancer.store import DashboardStore

awaysum = pytest.importorskip("tabmancer.awaysum", reason="the summary is not here yet")
if not hasattr(awaysum, "summary"):
    pytest.skip("the summary has its shapes only, no functions yet", allow_module_level=True)


@pytest.fixture
def world(fake_home, tmp_path, monkeypatch) -> awayworld.World:
    return awayworld.World(fake_home, tmp_path, monkeypatch)


def summed(world: awayworld.World, since):
    snap = DashboardStore(ask_limits=False).poll()
    return awaysum.summary(snap, since.timestamp(), world.now.timestamp(), notes=world.notes)


def named(item) -> str:
    """As awayworld names it: a session of no team by its id, a member that waits as team-member, a team by name."""
    if not item.team:
        return item.sessions[0]
    return f"{item.team}-{item.name}" if item.what == awaysum.WAITS else item.team


def of(summary, what: str) -> set[str]:
    return {named(item) for item in summary.items if item.what == what}


@pytest.mark.parametrize("morning", awayworld.MORNINGS, ids=lambda m: m.__name__)
def test_the_morning_is_told_as_it_was(world, morning):
    since, expected = morning(world)
    told = summed(world, since)
    assert (of(told, awaysum.WAITS), of(told, awaysum.DONE), of(told, awaysum.STUCK)) == (
        expected.waiting, expected.done, expected.stuck)
    assert {named(i) for i in told.items if i.working} == expected.working
    assert told.finished == len(expected.done - expected.working)
    assert len(told.items) == len(expected.waiting) + len(expected.done) + len(expected.stuck)  # one line each


def test_the_one_that_waits_longest_is_first_and_waiting_comes_before_what_is_done(world):
    awayworld.member_asked(world)
    world.session("later", [world.asked(world.ago(3)), world.question(world.ago(2), "And this?")], live="waiting",
                  waitingFor="input needed")
    told = summed(world, world.ago(10.5))
    assert [(i.what, named(i)) for i in told.items] == [
        (awaysum.WAITS, "shop-api"), (awaysum.WAITS, "later"), (awaysum.DONE, "shop")]
    assert "Which currency?" in told.items[0].words


@pytest.mark.parametrize("minutes, comes", awayworld.LENGTHS)
def test_how_long_you_were_away_says_what_comes(minutes, comes):
    start = awayworld.last_morning().timestamp()
    wanted = {"": "", "line": awaysum.LINE, "summary": awaysum.OPEN}[comes]
    assert awaysum.due(start, start + minutes * 60) == wanted


def test_the_length_is_in_seconds_gone_by_not_in_clock_hours():
    """A night the clocks changed: the hours on the wall are one more or less than the time gone by."""
    start = 1_792_278_000.0  # any moment: only what has passed counts
    assert awaysum.due(start, start + 3 * 3600 + 59 * 60) == awaysum.LINE
    assert awaysum.due(start, start + 4 * 3600) == awaysum.OPEN


def test_switched_off_nothing_comes():
    assert awaysum.due(0.0, 5 * 3600, on=False) == ""


def test_an_absence_told_once_is_not_told_again():
    back = 5 * 3600.0
    assert awaysum.due(0.0, back, shown=back) == ""
    assert awaysum.due(0.0, back, shown=back + 60) == ""
    assert awaysum.due(back + 120, back + 120 + 5 * 3600, shown=back + 60) == awaysum.OPEN  # the next one is


# --- the strip of hours -------------------------------------------------------------------------------------


def stripped(world: awayworld.World, morning):
    since, expected = morning(world)
    told = summed(world, since)
    return told, awaysum.strip(told), expected


def covers(told, strip) -> None:
    """Twelve columns at most, one after another, over all of the time told."""
    columns = strip.columns
    assert 0 < len(columns) <= 12
    assert all(a.end == b.start for a, b in pairwise(columns))
    assert columns[0].start <= told.start and columns[-1].end >= told.end
    assert all(column.start <= m.at <= column.end for column in columns for m in column.marks)


def marked(strip) -> list[tuple[str, str]]:
    return [(m.name, m.what) for column in strip.columns for m in column.marks]


@pytest.mark.parametrize("morning", awayworld.MORNINGS, ids=lambda m: m.__name__)
def test_the_strip_covers_the_time_and_marks_only_what_is_told(world, morning):
    told, strip, expected = stripped(world, morning)
    covers(told, strip)
    assert {name for name, what in marked(strip) if what == awaysum.DONE} <= expected.done
    assert {name for name, what in marked(strip) if what == awaysum.STUCK} <= expected.stuck


def test_nine_hours_from_midnight_are_nine_columns_of_an_hour(world):
    w = world
    w.session("notes", [w.asked(w.ago(5)), w.replied(w.ago(3, 30))])  # done at 05:30
    told = summed(w, w.ago(9))  # away since 00:00
    strip = awaysum.strip(told)
    assert strip.step == 1 and len(strip.columns) == 9
    assert [datetime.fromtimestamp(c.start).hour for c in strip.columns] == list(range(9))
    assert [n for n, c in enumerate(strip.columns) if c.marks] == [5]


def test_two_days_are_columns_of_six_hours(world):
    _, strip, _ = stripped(world, awayworld.two_days)
    assert strip.step == 6 and len(strip.columns) == 9  # from 09:00: the first and the last are cut into
    assert {datetime.fromtimestamp(c.start).hour for c in strip.columns} == {0, 6, 12, 18}
    assert marked(strip) == [("old", awaysum.DONE), ("new", awaysum.DONE)]


def test_three_finishes_in_an_hour_are_one_mark_the_last(world):
    _, strip, _ = stripped(world, awayworld.thrice_in_an_hour)
    assert marked(strip) == [("quick", awaysum.DONE)]
    (mark,) = (m for column in strip.columns for m in column.marks)
    assert mark.at == world.ago(3, 20).timestamp()


@pytest.mark.parametrize("day, hours", [((2026, 3, 29), 8), ((2026, 10, 25), 10)], ids=("forward", "back"))
def test_a_night_the_clocks_change_is_covered_in_columns_of_the_wall(day, hours):
    zoneinfo = pytest.importorskip("zoneinfo")
    try:
        berlin = zoneinfo.ZoneInfo("Europe/Berlin")
    except zoneinfo.ZoneInfoNotFoundError:
        pytest.skip("no time zone data on this machine")
    year, month, date = day
    start = datetime(year, month, date - 1, 22, tzinfo=berlin).timestamp()
    end = datetime(year, month, date, 7, tzinfo=berlin).timestamp()
    assert end - start == hours * 3600  # the night is so long, whatever the wall says
    told = awaysum.Summary(start, end, (), 0, 0.0)
    strip = awaysum.strip(told, berlin)
    covers(told, strip)
    walls = [datetime.fromtimestamp(c.start, berlin).hour for c in strip.columns]
    assert strip.step == 1 and walls[0] == 22 and len(set(walls)) == len(walls)  # an hour told twice is one column


# --- the window's own times: what it saw, and what comes of it ----------------------------------------------


class Window:
    """The window's reader and watch on a clock set by hand: hours ago, of the world's morning."""

    def __init__(self, world: awayworld.World):
        self.world, self.now = world, world.now.timestamp()
        self.reader = Reader(clock=lambda: self.now)
        self.snap = DashboardStore(ask_limits=False).poll()
        self.watch = awaysum.Watch(self.reader)

    def at(self, hours_ago: float, front: bool | None = None) -> str:
        """The window as it is then: a reading of the store (front: and it comes to the front, or leaves it).
        What the watch says is due."""
        self.now = self.world.ago(hours_ago).timestamp()
        if front is not None:
            self.reader.front(front)
        self.reader.look(self.snap)
        return self.watch.look(self.snap)[0]


def test_the_computer_slept_under_a_window_in_front_and_that_time_was_away(world):
    awayworld.night_team_done(world)
    window = Window(world)
    window.at(10.5, front=True)
    assert window.at(10.495) == ""
    assert window.at(0) == awaysum.OPEN  # nine hours and more with no look at all


def test_the_first_opening_says_nothing_and_the_next_time_away_is_told(world):
    awayworld.night_team_done(world)
    window = Window(world)
    assert window.at(10.5, front=True) == ""  # nothing is known of before
    assert window.at(10.49, front=False) == ""
    assert window.at(0, front=True) == awaysum.OPEN


def test_what_passed_while_it_was_switched_off_is_not_opened_when_it_is_switched_on(world):
    awayworld.night_team_done(world)
    window = Window(world)
    window.at(80, front=True)
    window.at(79.9, front=False)
    assert awaysum.set_on(False)
    assert window.at(1, front=True) == ""  # back after three days, switched off: nothing
    assert awaysum.set_on(True)
    assert window.at(0.9) == ""  # that absence is over and gone


def untouched(window: Window, from_hours: float, to_hours: float) -> None:
    """The window left as it is, in front, its readings going on: more often than what would read as sleep."""
    window.now = window.world.ago(from_hours).timestamp()
    end = window.world.ago(to_hours).timestamp()
    while window.now < end:
        window.now = min(window.now + 25, end)
        window.reader.look(window.snap)


def test_a_window_in_front_all_night_and_not_touched_is_time_away_all_the_same(world):
    awayworld.night_team_done(world)
    window = Window(world)
    window.at(8.9, front=True)  # after your last prompt of the night
    window.reader.touched()
    untouched(window, 8.9, 1.5)
    window.now = world.ago(1.5).timestamp()
    window.reader.touched()
    assert window.watch.look(window.snap)[0] == awaysum.OPEN
    told = window.watch.look(window.snap)[1]
    assert told.start == world.ago(8.9).timestamp() + 15 * 60  # you are there for so long after a touch
    assert told.back == world.ago(1.5).timestamp()


def test_fifty_minutes_of_only_reading_are_no_time_away(world):
    awayworld.night_team_done(world)
    window = Window(world)
    window.at(1, front=True)
    window.reader.touched()
    untouched(window, 1, 10 / 60)
    window.reader.touched()
    assert window.watch.look(window.snap) == ("", None)
