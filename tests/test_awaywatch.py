"""When the "while you were away" summary is due (awaysum.Watch), its strip of hours, and whose commits it counts."""

from __future__ import annotations

import os
import subprocess
import threading
import time
import tracemalloc
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_lasthour import World, asked, ends, gave, iso, local, reply, use

from tabmancer import awaysum, config, hourtrace, lasthour
from tabmancer.launch import DEFAULT_CONTINUE_PROMPT

H = 60  # minutes


class Away(World):
    def snap(self):
        return SimpleNamespace(sessions=self.sessions, team_states=self.teams, lone_said=[], hidden=set(), armed={})

    def one(self, sid, *records, prompted=None, **more):
        super().one(sid, *records, **({"last_active": local(0)} | more))
        self.sessions[sid].prompt_at = None if prompted is None else local(prompted)
        return self

    def front(self, start, end=None):
        """The window in front from so many minutes before NOW to so many."""
        now = self.now
        self.now = now - start * 60
        self.reader.front(True)
        if end is not None:
            self.now = now - end * 60
            self.reader.front(False)
        self.now = now
        return self


@pytest.fixture
def world(tmp_path):
    config.write_json(awaysum.FILE, {"shown": 0.0})  # it has run here before
    return Away(tmp_path)


@pytest.fixture
def night(world):
    """You left nine hours ago; one session finished five hours ago."""
    world.one("api", asked(10 * H), reply(6 * H, use("a", "make")), gave(5.1 * H, "a", "ok"), ends(5 * H), live="idle", since=local(5 * H),
              closing="The endpoints are in.", prompted=10 * H)
    return world.front(11 * H, 9 * H)


def test_nothing_is_due_until_the_window_is_in_front_again_and_then_once(night):
    watch = awaysum.Watch(night.reader)
    assert watch.look(night.snap()) == ("", None)
    night.front(0)
    how, told = watch.look(night.snap())
    assert how == awaysum.OPEN and [i.words for i in told.items] == ["The endpoints are in."]
    assert (round((night.now - told.start) / 60), told.back, told.end) == (9 * H, night.now, night.now)
    assert watch.look(night.snap())[0] == awaysum.OPEN  # not shown yet
    watch.shown()
    assert watch.look(night.snap()) == ("", None) == awaysum.Watch(night.reader).look(night.snap())  # the next window neither
    assert watch.latest(night.snap()).items == told.items  # the key
    assert list(config.read_json(awaysum.FILE)) == ["shown"]


def test_under_four_hours_it_is_a_line_and_switched_off_or_watching_nothing(world):
    world.one("api", asked(3 * H), reply(2.5 * H, use("a", "make")), ends(1.5 * H), live="idle", since=local(1.5 * H)).front(5 * H, 2 * H).front(0)
    watch = awaysum.Watch(world.reader)
    assert awaysum.set_on(False) and watch.look(world.snap()) == ("", None) and len(watch.latest(world.snap()).items) == 1
    assert awaysum.set_on(True)
    world.reader.acts = False
    assert watch.look(world.snap()) == ("", None)
    world.reader.acts = True
    assert watch.look(world.snap()) == ("", None)  # it was off while that passed
    config.write_json(awaysum.FILE, {"shown": 0.0})
    assert awaysum.Watch(world.reader).look(world.snap())[0] == awaysum.LINE


def test_back_in_a_terminal_it_waits_for_the_window_and_tells_of_the_time_away(night):
    night.one("new", asked(1 * H), asked(30), asked(2), live="busy", prompted=2)  # the list tells the last prompt alone
    night.front(0)
    how, told = awaysum.Watch(night.reader).look(night.snap())
    assert how == awaysum.OPEN and round((night.now - told.back) / 60) == 1 * H


def test_what_you_wrote_meanwhile_is_found_in_the_transcript(world, monkeypatch):
    world.one("api", *(asked(m) for m in range(8 * H, 0, -50)), ends(1), live="idle", since=local(1), prompted=30)
    world.front(9 * H, 8 * H).front(0)
    watch = awaysum.Watch(world.reader)
    assert watch.look(world.snap()) == ("", None)
    monkeypatch.setattr(hourtrace, "Trace", None)  # and not looked for again
    assert watch.look(world.snap()) == ("", None)


def test_what_tabmancer_typed_does_not_make_you_be_there(night):
    night.one("limit", asked(4 * H, DEFAULT_CONTINUE_PROMPT), ends(3 * H), live="idle", since=local(3 * H), prompted=4 * H, last_prompt=DEFAULT_CONTINUE_PROMPT)
    night.front(0)
    assert awaysum.Watch(night.reader).look(night.snap())[0] == awaysum.OPEN


def test_nothing_came_of_it_or_nobody_knows_when_you_were_there(world):
    watch = awaysum.Watch(world.reader)
    world.front(0)
    assert watch.latest(world.snap()) == awaysum.Summary(world.now, world.now, (), 0, 0.0)
    world.reader = lasthour.Reader(clock=lambda: world.now)
    world.front(9 * H, 8 * H).front(0)
    watch = awaysum.Watch(world.reader)
    assert watch.look(world.snap()) == ("", None)
    told = watch.latest(world.snap())
    assert not told.items and told.back == world.now


def touch(world, *minutes):
    now = world.now
    for ago in minutes:
        world.now = now - ago * 60
        world.reader.touched()
    world.now = now
    return world


def left(world, told):
    return round((world.now - told.start) / 60)


@pytest.mark.parametrize("asleep", [False, True])
def test_the_window_left_in_front_overnight_is_no_presence(world, asleep):
    world.one("api", asked(10 * H), reply(6 * H, use("a", "make")), gave(5.1 * H, "a", "ok"), ends(5 * H), live="idle", since=local(5 * H), prompted=10 * H)
    world.front(11 * H)
    touch(world, 11 * H, 10 * H + 55, 10 * H + 45, 9 * H + 15, 9 * H)
    now, watch = world.now, awaysum.Watch(world.reader)
    for ago in [*(s / 60 for s in range(9 * H * 60, int(8.5 * H * 60) if asleep else 60, -25)), 1]:  # asleep: nobody looked in between
        world.now = now - ago * 60
        world.reader.look(world.snap())
        assert watch.look(world.snap()) == ("", None), ago  # nobody is there to see it
    world.now = now
    touch(world, 0)
    how, told = watch.look(world.snap())
    assert how == awaysum.OPEN and left(world, told) == 8 * H + 45 and told.back == now  # a quarter after the last touch
    world.reader.look(world.snap())
    world.reader.close()  # and all of it is known to the next window
    world.reader = lasthour.Reader(clock=lambda: world.now)
    assert left(world, awaysum.Watch(world.reader).latest(world.snap())) == 8 * H + 45
    kept = config.read_json("hours.json")
    assert set(kept) == {"format", "looked", "front", "waits", "touches", "since"}


def test_reading_for_fifty_minutes_is_no_time_away(world):
    world.one("api", asked(3 * H), ends(30), live="idle", since=local(30), prompted=3 * H).front(2 * H)
    touch(world, 2 * H, 50, 0)
    assert awaysum.Watch(world.reader).look(world.snap()) == ("", None)


def test_notes_from_before_touches_were_known_count_as_before(world):
    world.front(9 * H, 3 * H).front(2.5 * H)  # by an older version, six hours in front
    touch(world, 60, 0)
    spans, there = world.reader.fronts()
    assert there and [[round((world.now - at) / 60) for at in span] for span in spans] == [[9 * H, 3 * H], [150, 45], [0, 0]]


def test_a_move_over_the_window_behind_others_is_no_touch(world):
    world.front(9 * H, 8 * H)
    touch(world, 7 * H, 6 * H)
    assert world.reader.fronts()[1] is False and world.reader._notes.touches == []


def test_the_first_time_it_runs_it_tells_nothing_of_before(night):
    config.write_json(awaysum.FILE, {})
    night.front(0)
    watch = awaysum.Watch(night.reader)
    assert watch.look(night.snap()) == ("", None) and config.read_json(awaysum.FILE) == {"shown": night.now}
    assert watch.latest(night.snap()).items  # the key does


def test_switched_on_again_it_does_not_open_what_passed_meanwhile(night):
    night.front(0)
    watch = awaysum.Watch(night.reader)
    assert watch.look(night.snap())[0] == awaysum.OPEN
    awaysum.set_on(False)
    assert watch.look(night.snap()) == ("", None)
    awaysum.set_on(True)
    assert watch.look(night.snap()) == ("", None)
    config.write_json(awaysum.FILE, {"shown": 0.0})
    awaysum.set_on(True)  # it was on: nothing changes
    assert config.read_json(awaysum.FILE) == {"shown": 0.0}
    awaysum.set_on(False)
    awaysum.set_on(True)  # with no window to see it
    assert config.read_json(awaysum.FILE)["shown"] > night.now - 86400


def test_two_days_away_are_known_after_the_notes_were_saved_again(world):
    world.front(50 * H, 48 * H).front(0)
    world.reader.look(world.snap())
    world.reader.close()
    world.reader = lasthour.Reader(clock=lambda: world.now)
    assert round((world.now - awaysum.Watch(world.reader).latest(world.snap()).start) / 60) == 48 * H


def test_an_error_of_the_api_is_no_finish(world):
    world.one("api", asked(3 * H), reply(2 * H, {"type": "text", "text": "API Error: 500"}, stop="stop_sequence", isApiErrorMessage=True, error="server_error"),
              live="idle", since=local(2 * H))
    told = awaysum.summary(world.snap(), world.now - 4 * 3600, world.now)
    assert [i.what for i in told.items] == [awaysum.STUCK] == [m.what for m in told.marks] and told.finished == 0


def test_only_its_own_commits_count_whoever_works_in_the_folder(world, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def commit(minutes, name, *more):
        env = {**os.environ, "GIT_COMMITTER_DATE": iso(minutes), "GIT_AUTHOR_DATE": iso(minutes)}
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", name, *more],
                       check=True, env=env)

    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for minutes in (300, 119.5, 100, 59.5):
        commit(minutes, str(minutes))
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "other", "HEAD~1"], check=True)  # its last is on another branch
    world.one("api", asked(3 * H), reply(120, use("a", "git add .\ngit commit -m x")), gave(119, "a", "ok"), reply(60, use("b", "git commit -m y")),
              gave(59, "b", "ok"), ends(50), live="idle", since=local(50), cwd=str(repo))
    world.one("ui", asked(3 * H), ends(100), live="idle", since=local(100), cwd=str(repo))
    told = awaysum.summary(world.snap(), world.now - 4 * 3600, world.now)
    assert {i.sessions[0]: i.commits for i in told.items} == {"api": 2, "ui": 0}



def test_git_is_asked_once_a_folder_and_one_that_hangs_holds_the_summary_up_no_longer_than_its_wait(world, tmp_path, monkeypatch):
    slow, quick, asks, go = tmp_path / "slow", tmp_path / "quick", [], threading.Event()
    for name, folder in (("api", quick), ("ui", quick), ("docs", slow)):
        folder.mkdir(exist_ok=True)
        world.one(name, asked(3 * H), reply(120, use("a", "git commit -m x")), gave(119, "a", "ok"), ends(50), live="idle", since=local(50),
                  cwd=str(folder))

    def run(command, **_):
        folder = Path(command[command.index("-C") + 1])
        asks.append(folder.name)
        if folder == slow:
            go.wait(20)
        return subprocess.CompletedProcess(command, 0, stdout=f"abc {int(world.now - 119.5 * 60)}\n", stderr="")

    monkeypatch.setattr(awaysum.shutil, "which", lambda name: name)
    monkeypatch.setattr(awaysum.subprocess, "run", run)
    monkeypatch.setattr(awaysum, "GIT_WAIT", 0.3)
    try:
        began = time.monotonic()
        told = awaysum.summary(world.snap(), world.now - 4 * 3600, world.now)
        assert time.monotonic() - began < 10  # not till it is told
    finally:
        go.set()
    assert {i.sessions[0]: i.commits for i in told.items} == {"api": 1, "ui": 1, "docs": 0}
    assert sorted(asks) == ["quick", "slow"]


# --- the strip of hours ------------------------------------------------------------------------------------------------

def told(start, end, *marks):
    return awaysum.Summary(start, end, (), 0, 0.0, marks=tuple(awaysum.Mark(at, sid, sid, "", what) for at, sid, what in marks))


@pytest.mark.parametrize("hours, step, many", [(1, 1, 2), (9, 1, 10), (11, 1, 12), (12, 2, 7), (30, 3, 11), (48, 6, 9), (72, 12, 7), (10 * 24, 24, 11), (14 * 24, 48, 8), (400 * 24, 34 * 24, 12)])
def test_a_column_stands_for_as_many_hours_as_keep_it_to_twelve(hours, step, many):
    start = datetime(2026, 12, 20, 22, 30, tzinfo=timezone.utc)
    made = awaysum.strip(told(start.timestamp(), (start + timedelta(hours=hours)).timestamp()), timezone.utc)
    assert (made.step, len(made.columns)) == (step, many)
    assert made.columns[0].start <= start.timestamp() < made.columns[0].end
    assert all(a.end == b.start for a, b in zip(made.columns, made.columns[1:], strict=False))
    assert all(datetime.fromtimestamp(c.start, timezone.utc).hour % min(step, 24) == 0 for c in made.columns)


@pytest.mark.parametrize("start, end", [
    (0.0, 1.8e9), (1.0, 1.8e9), (1.0, 1e11), (1.8e9, 1.8e9 + 400 * 86400), (1.8e9, 0.0), (1.8e9, 1.8e9), (-5e9, 1.8e9), (0.0, 1e300), (float("nan"), 1.8e9), (0.0, float("inf"))])
def test_a_broken_clock_takes_neither_memory_nor_time(start, end):
    """An endless count of steps once filled the computer's memory here."""
    tracemalloc.start()
    began = time.perf_counter()
    try:
        made = awaysum.strip(told(start, end, (start, "a", "done")))
        most = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(made.columns) <= awaysum.COLUMNS and most < 5_000_000 and time.perf_counter() - began < 5


def test_no_time_away_reaches_further_back_than_the_list(world, monkeypatch):
    begins = []
    real = hourtrace.Trace
    monkeypatch.setattr(hourtrace, "Trace", lambda path, cli, begin: begins.append(begin) or real(path, cli, begin))
    world.one("api", asked(3 * H), ends(2 * H), live="idle", since=local(2 * H))
    world.reader._notes = lasthour.Notes()
    world.reader._notes.front = [[0.0, 10.0]]
    world.front(0)
    told = awaysum.Watch(world.reader).latest(world.snap())
    awaysum.summary(world.snap(), 0.0, world.now)
    assert begins and min(begins) >= world.now - awaysum.FURTHEST and round((world.now - told.start) / 60) == 3 * H


def test_a_sessions_last_finish_in_a_column_and_every_halt():
    marks = [(600, "a", "done"), (700, "b", "done"), (900, "a", "done"), (950, "a", "stuck"), (3600, "a", "done"), (7200, "b", "done")]
    made = awaysum.strip(told(1.0, 7200.0, *marks), timezone.utc)
    assert [[(m.at, m.session, m.what) for m in c.marks] for c in made.columns] == [[marks[1], marks[2], marks[3]], [marks[4], marks[5]]]


class Zone(tzinfo):
    """The clocks go from two hours ahead to one at 03:00 on 25 October, and from one to two at 02:00 on 28 March."""

    def utcoffset(self, moment):
        at = moment.replace(tzinfo=None)
        summer = at < datetime(2026, 10, 25, 3) and not (at >= datetime(2026, 10, 25, 2) and moment.fold) or at >= datetime(2027, 3, 28, 3)
        return timedelta(hours=2 if summer else 1)

    def dst(self, moment):
        return self.utcoffset(moment) - timedelta(hours=1)

    def tzname(self, moment):
        return "here"

    def fromutc(self, moment):
        at = moment.replace(tzinfo=None)
        summer = at < datetime(2026, 10, 25, 1) or at >= datetime(2027, 3, 28, 1)
        return (moment + timedelta(hours=2 if summer else 1)).replace(fold=int(datetime(2026, 10, 25, 1) <= at < datetime(2026, 10, 25, 2)))


@pytest.mark.parametrize("day, hours, lengths", [((2026, 10, 25), [0, 1, 2, 3, 4], [1, 1, 2, 1, 1]), ((2027, 3, 28), [0, 1, 3, 4], [1, 1, 1, 1])])
def test_a_night_the_clocks_change_has_each_hour_once(day, hours, lengths):
    zone = Zone()
    made = awaysum.strip(told(datetime(*day, 0, 0, tzinfo=zone).timestamp(), datetime(*day, 5, 0, tzinfo=zone).timestamp()), zone)
    assert [datetime.fromtimestamp(c.start, zone).hour for c in made.columns] == hours
    assert [(c.end - c.start) / 3600 for c in made.columns] == lengths
