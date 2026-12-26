"""The history: every finished day kept as a summary, so the stats reach back past the transcripts
Claude Code deletes, and Claude Code's own record (stats-cache.json) for the days before."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from tabmancer import history
from tabmancer import tokens as T
from tabmancer.config import config_dir, write_json


def stamp(days_ago: int, hour: int = 12) -> str:
    day = date.today() - timedelta(days=days_ago)
    moment = datetime(day.year, day.month, day.day, hour, 30).astimezone(timezone.utc)
    return moment.isoformat().replace("+00:00", "Z")


def reply(message_id: str, days_ago: int, output: int = 10, read: int = 1000, hour: int = 12, tool: str = ""):
    content = [{"type": "text", "text": "ok"}]
    if tool:
        content.append({"type": "tool_use", "id": f"t{message_id}", "name": tool, "input": {}})
    return {"type": "assistant", "cwd": "C:/work/demo", "timestamp": stamp(days_ago, hour),
            "message": {"id": message_id, "model": "claude-opus-5-5", "role": "assistant", "content": content,
                        "usage": {"input_tokens": 2, "cache_creation_input_tokens": 50,
                                  "cache_read_input_tokens": read, "output_tokens": output}}}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    (tmp_path / "projects" / "C--work-demo").mkdir(parents=True)
    return tmp_path


def write(home, name, records):
    path = home / "projects" / "C--work-demo" / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n", encoding="utf-8")
    return path


def ordinal(days_ago: int) -> int:
    return (date.today() - timedelta(days=days_ago)).toordinal()


def test_finished_days_are_kept_and_today_is_not(home):
    write(home, "s1", [reply("a", 3, hour=10, tool="Bash"), reply("b", 3, hour=10), reply("c", 0)])
    T.collect(14)  # every count keeps the days it has seen finish
    kept = history.load()
    assert set(kept) == {ordinal(3)}  # not today: it is not over
    day = kept[ordinal(3)]
    assert day.use.output == 20 and day.use.cache_read == 2000 and day.sessions == 1
    assert day.models["claude-opus-5-5"].output == 20 and day.tools == {"Bash": 1}
    assert sum(day.hours) == day.seconds > 0 and day.hours[10] > 0  # the hour it was worked in
    (folder, (use, sessions, seconds)), = day.projects.items()
    assert folder == "C:/work/demo" and use.output == 20 and sessions == 1 and seconds == day.seconds


def test_a_kept_day_stands_in_once_its_transcript_is_gone(home):
    gone = write(home, "old", [reply("a", 3, output=500), reply("b", 3, output=500)])
    write(home, "new", [reply("c", 0)])
    T.collect(14)
    gone.unlink()  # Claude Code's cleanup
    plain = T.collect(14)
    assert plain.daily()[-4].output == 0  # the files alone have lost it
    report = history.collect(14)
    assert report.daily()[-4].output == 1000 and report.total().output == 1010
    assert report.models["claude-opus-5-5"].output == 1010
    assert report.activity.day_seconds[-4] > 0 and report.activity.sessions_per_day[-4] == 1
    assert ordinal(3) in report.archive and ordinal(0) not in report.archive
    assert history.load()[ordinal(3)].use.output == 1000  # a smaller count never writes over a day kept


def test_the_sessions_still_there_stay_when_one_file_of_the_day_is_gone(home):
    gone = write(home, "old", [reply("a", 3, hour=9, output=500, tool="Bash"), reply("b", 3, hour=9, output=500)])
    write(home, "stays", [reply("c", 3, hour=15, output=70, tool="Read")])
    T.collect(14)
    whole = history.collect(14)
    assert not whole.archive
    gone.unlink()
    report = history.collect(14)
    assert report.archive[ordinal(3)].part and "stays" in report.per_session()
    assert report.total() == whole.total() and report.models == whole.models
    assert report.tools() == whole.tools() == {"Bash": 1, "Read": 1} and report.calls() == 2
    now, then = report.activity, whole.activity
    assert now.sessions_per_day == then.sessions_per_day and now.day_seconds == pytest.approx(then.day_seconds, abs=1)
    assert report.archive[ordinal(3)].use.output == 1000 and report.archive[ordinal(3)].sessions == 1


def test_what_is_missing_is_never_negative_and_never_too_much():
    use = {"a": T.Tokens(input=60), "b": T.Tokens(input=40)}
    kept = T.Day(T.Tokens(input=100), {"m": T.Tokens(input=100)}, {k: (u, 1, 50.0) for k, u in use.items()}, 100.0,
                 sessions=2, tools={"Bash": 3})
    moved = T.Day(T.Tokens(input=60), {"n": T.Tokens(input=60)}, {"c": (T.Tokens(input=60), 1, 50.0)}, 130.0,
                  sessions=3, tools={"Bash": 9})  # a's session is in another folder now, and its model has another name
    left = history.missing(kept, moved)
    assert left.use.total == 40 == sum(u.total for u in left.models.values())
    assert sum(u.total for u, _, _ in left.projects.values()) == 40
    assert left.seconds == 0 == sum(left.hours) and left.sessions == 0 and left.tools == {}


def test_claude_codes_record_adds_only_what_the_files_do_not_tell():
    kept = T.Day(T.Tokens(unsplit=1000), {"m": T.Tokens(unsplit=1000)}, sessions=5, calls=9, source="claude")
    left = history.missing(kept, T.Day(T.Tokens(input=100, output=20), {"m": T.Tokens(input=100, output=20)}, sessions=2,
                                       tools={"Bash": 4}))
    assert left.use == T.Tokens(unsplit=880) == left.models["m"] and left.sessions == 3 and left.calls == 5


def test_a_day_is_kept_again_when_a_count_finds_more_in_it(home):
    write(home, "s1", [reply("a", 2)])
    T.collect(14)
    write(home, "s2", [reply("b", 2, output=90)])
    T.collect(14)
    assert history.load()[ordinal(2)].use.output == 100


def test_claude_codes_own_record_tells_the_days_before(home):
    (home / "stats-cache.json").write_text(json.dumps({
        "version": 5,
        "dailyActivity": [{"date": (date.today() - timedelta(days=40)).isoformat(), "messageCount": 9,
                           "sessionCount": 3, "toolCallCount": 70},
                          {"date": "not a date", "sessionCount": 1}, "odd"],
        "dailyModelTokens": [{"date": (date.today() - timedelta(days=40)).isoformat(),
                              "tokensByModel": {"claude-opus-5": 5000, "claude-haiku-5-5": "lots", "x": -3}}],
    }), encoding="utf-8")
    write(home, "s1", [reply("a", 0)])
    days = history.claude_days()
    assert set(days) == {ordinal(40)}
    day = days[ordinal(40)]
    assert day.source == "claude" and day.use.unsplit == 5000 and day.use.total == 5000
    assert day.sessions == 3 and day.calls == 70 and set(day.models) == {"claude-opus-5"}
    report = history.collect(None)  # all of it: from Claude Code's first day
    assert report.first == date.today() - timedelta(days=40) and report.days == 41
    assert report.total().unsplit == 5000 and report.total().total == 5000 + 1062
    assert report.activity.sessions_per_day[0] == 3 and report.calls() == 70


def test_odd_history_files_are_read_as_far_as_they_make_sense(home):
    write_json(history.FILE, {"format": history.FORMAT, "days": {
        "2026-01-02": {"use": [1, 2, 3, 4], "hours": ["x"], "projects": {"f": [[1], 2]}, "seconds": "long"},
        "nonsense": {}, "2026-01-03": "odd"}})
    kept = history.load()
    assert list(kept) == [date(2026, 1, 2).toordinal()]
    day = kept[date(2026, 1, 2).toordinal()]
    assert day.use.total == 10 and day.hours == [0.0] * 24 and day.projects == {} and day.seconds == 0
    write_json(history.FILE, {"format": 99, "days": {}})
    assert history.load() == {}


def kept_days(home, *stamps):
    history.save({date.fromisoformat(stamp).toordinal(): T.Day() for stamp in stamps})
    assert len(history.load()) == len(stamps)


def test_what_is_kept_is_not_written_over_while_it_cannot_be_read(home, monkeypatch):
    kept_days(home, "2026-01-05", "2026-01-06")
    said = {date(2026, 1, 5).toordinal(): {"words": 1}}
    with monkeypatch.context() as held:
        held.setattr("tabmancer.config.read_json", lambda *_a, **_k: None)  # as a file another program holds reads
        history.keep_said(said)
        write(home, "s1", [reply("a", 3)])
        T.collect(14)  # it keeps the days it has seen finish
    assert len(history.load()) == 2 and all(day.said is None for day in history.load().values())
    history.keep_said(said)
    assert history.load()[date(2026, 1, 5).toordinal()].said == {"words": 1}


def test_a_newer_tabmancers_history_is_left_and_a_broken_one_is_put_aside(home):
    path = config_dir() / history.FILE
    write_json(history.FILE, {"format": history.FORMAT + 1, "days": {"2026-01-05": "in another way"}})
    before = path.read_bytes()
    history.keep_said({1: {}})
    assert path.read_bytes() == before
    path.write_text('{"format": 1, "days": {', encoding="utf-8")
    history.keep_said({1: {}})
    assert path.with_name("history-broken.json").read_text(encoding="utf-8") == '{"format": 1, "days": {'
    assert history.load() == {}


def test_the_history_waits_for_another_tabmancer_and_leaves_it_when_that_takes_long(home, monkeypatch):
    kept_days(home, "2026-01-05")
    monkeypatch.setattr("tabmancer.config.BUSY_TRIES", 2)
    with history.locked(history.FILE):
        history.keep_said({date(2026, 1, 5).toordinal(): {"words": 1}})
    assert history.load()[date(2026, 1, 5).toordinal()].said is None
