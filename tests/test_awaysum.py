"""The "while you were away" summary (awaysum.py) over the made-up mornings (awayworld.py): the files are read by
the dashboard's own store, and what is said of them is checked against what there is to say."""

from __future__ import annotations

import awayworld
import pytest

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
