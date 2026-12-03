"""Antigravity's quota as plan limits for the stats (agy.quota_limits, status_limits, quota_readings, usage.AGY_HISTORY):
what agy's /usage table says is LEFT becomes how much is USED, as Claude's limits are, kept at the time it was
read in a history of its own (so the terminal's limits and the top bar never see it). Made-up tables only."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from tabmancer import agy, agystatus, usage
from tabmancer.statstext import read_words

READ = datetime(2026, 12, 2, 9, 12, tzinfo=timezone.utc)
ROWS = [["Gemini Models", "Weekly Limit Remaining", "93%", "2026-12-09T07:16:24Z"],
        ["Gemini Models", "Five Hour Limit Remaining", "77%", "2026-12-02T14:16:24Z"],
        ["Claude and GPT models", "Weekly Limit Remaining", "0%", "2026-12-05T14:48:38Z"],
        ["Gemini 4 Argon", "Gemini 4 Argon Weekly Limit", "<1%", "2026-12-04T07:02:59Z"],
        ["Gemini 4 Neon", "Gemini 4 Neon Weekly Limit", "n/a", ""],
        ["Odd"]]


def table(read_at: datetime = READ, rows=None) -> dict:
    return {"read_at": read_at.isoformat(timespec="seconds"), "rows": [r for r in (rows or ROWS) if len(r) >= 3],
            "out": {}, "unreadable": ""}


def local(moment: datetime) -> datetime:
    return moment.astimezone().replace(tzinfo=None)


def test_a_table_becomes_limits_that_say_how_much_is_used_with_a_label_per_family_and_window():
    read_at, limits = agy.quota_limits(table())
    assert read_at == local(READ)
    assert [(lim.label, lim.percent) for lim in limits] == [
        ("agy Gemini models week", 7), ("agy Gemini models 5h", 23), ("agy Claude and GPT models week", 100),
        ("agy Gemini 4 Argon week", 99)]  # "<1%" left is still some left: 99 used, not 100; no share: left out
    assert limits[0].resets == local(datetime(2026, 12, 9, 7, 16, 24, tzinfo=timezone.utc))
    assert limits[1].resets == local(datetime(2026, 12, 2, 14, 16, 24, tzinfo=timezone.utc))
    assert agy.quota_limits({"read_at": "", "rows": []}) == (None, [])
    assert agy.quota_limits({"rows": [["Gemini Models", "Some Limit", "50%", "x"]]})[1][0].label == "agy Gemini models limit"
    assert agy.quota_limits({"rows": [["Gemini Models", "Some Limit", "50%", "x"]]})[1][0].resets is None
    epoch = agy.quota_limits({"rows": [["Claude and GPT models", "Weekly Limit Remaining", "100%", "1970-01-01T00:00:00Z"]]})
    assert epoch[1][0].percent == 0 and epoch[1][0].resets is None  # Go's zero/epoch time is never a reset


def entry(saved: datetime, quota: dict) -> dict:
    return {"saved_at": saved.timestamp(), "quota": quota}


def test_a_share_left_above_a_hundred_is_nothing_used():
    rows = [["Gemini Models", "Weekly Limit Remaining", "150%", ""]]
    assert [(lim.label, lim.percent) for lim in agy.quota_limits(table(rows=rows))[1]] == [("agy Gemini models week", 0)]


def test_what_agy_told_its_status_line_becomes_limits_too_off_buckets_left_out():
    saved = datetime(2026, 12, 2, 11, 0)
    got, limits = agy.status_limits(entry(saved, {
        "gemini": {"remaining_fraction": 0.25, "reset_in_seconds": 3600.0},
        "claude": {"remaining_fraction": 0.5, "reset_time": "2026-12-03T00:00:00Z"},
        "off": {"remaining_fraction": 0.9, "disabled": True},
        "empty": {"reset_in_seconds": 10.0}}))
    assert got == saved
    assert [(lim.label, lim.percent) for lim in limits] == [("agy gemini", 75), ("agy claude", 50)]
    assert limits[0].resets == saved + timedelta(hours=1)
    assert limits[1].resets == local(datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert agy.status_limits({}) == (None, []) and agy.status_limits({"saved_at": 1.0, "quota": {}}) == (None, [])
    only_off = entry(saved, {"off": {"remaining_fraction": 0.9, "disabled": True}})
    assert agy.status_limits(only_off) == (None, [])


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    return tmp_path


def test_readings_are_the_saved_table_at_its_read_time_not_now(config):
    now = local(READ) + timedelta(days=9)
    assert agy.quota_readings(14, now, table(), {}) != []
    got = agy.quota_readings(14, now, table(), {})
    assert {r.at for r in got} == {local(READ)} and len(got) == 4  # read nine days before: not stamped with now
    assert len(agy.quota_readings(7, now, table(), {})) == 4  # older than the chart's week: still the newest known
    assert len(agy.quota_readings(7, local(READ) + timedelta(days=30), table(), {})) == 4  # the edge
    assert agy.quota_readings(7, local(READ) + timedelta(days=30, seconds=1), table(), {}) == []  # too old to say
    assert agy.quota_readings(7, now, {"read_at": "", "rows": []}, {}) == []


def test_a_read_kept_in_the_history_is_not_added_twice_and_a_newer_status_line_follows_it(config):
    read_at, limits = agy.quota_limits(table())
    usage.record(limits, now=read_at, name=usage.AGY_HISTORY)
    now = read_at + timedelta(hours=1)
    got = agy.quota_readings(7, now, table(), {})
    assert len(got) == 4 and {r.at for r in got} == {read_at}  # the kept read and the saved table are one
    later = entry(read_at + timedelta(minutes=30), {"gemini": {"remaining_fraction": 0.5}})
    got = agy.quota_readings(7, now, table(), later)
    assert got[-1].label == "agy gemini" and got[-1].percent == 50 and got[-1].at == read_at + timedelta(minutes=30)
    older = entry(read_at - timedelta(minutes=30), {"gemini": {"remaining_fraction": 0.5}})
    assert all(r.label != "agy gemini" for r in agy.quota_readings(7, now, table(), older))  # the table is newer
    assert [r.at for r in got] == sorted(r.at for r in got)  # oldest first


def test_kept_reads_either_side_of_the_saved_table_are_listed_oldest_first(config):
    read_at = agy.quota_limits(table())[0]
    earlier = read_at - timedelta(hours=6)
    later = read_at + timedelta(hours=2)
    usage.record([usage.Limit("agy Gemini models 5h", 40, None, "")], now=earlier, name=usage.AGY_HISTORY)
    usage.record([usage.Limit("agy Gemini models 5h", 50, None, "")], now=later, name=usage.AGY_HISTORY)
    got = agy.quota_readings(7, read_at + timedelta(hours=3), table(), {})
    assert [r.at for r in got] == [earlier] + [read_at] * 4 + [later]  # oldest first, the saved table's four between
    assert got[0].percent == 40 and got[-1].percent == 50


def test_agys_readings_live_in_a_file_of_their_own(config):
    usage.record([usage.Limit("session", 10, None, "")], now=datetime(2026, 12, 2, 9, 0))
    usage.record([usage.Limit("agy Gemini models 5h", 20, None, "")], now=datetime(2026, 12, 2, 9, 5),
                 name=usage.AGY_HISTORY)
    now = datetime(2026, 12, 2, 10, 0)
    assert [r.label for r in usage.history(7, now)] == ["session"]
    assert [r.label for r in usage.history(7, now, name=usage.AGY_HISTORY)] == ["agy Gemini models 5h"]
    assert usage.last_by_account() == {} and usage.latest(now=now, max_age=10**6)[0].label == "session"
    assert [r.label for r in usage.chart_history(7, now)] == ["session"]  # the terminal's chart never has agy's
    assert (config / usage.AGY_HISTORY).is_file() and (config / usage.HISTORY_FILE).is_file()


def test_a_successful_quota_read_is_kept_in_agys_history_at_its_read_time(config, monkeypatch):
    out = "\n".join("\t".join(row) for row in ROWS if len(row) >= 3)
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: out)
    monkeypatch.setattr(agy, "_last_read", None)
    now = datetime(2026, 12, 2, 9, 12, tzinfo=timezone.utc)
    assert agy._refresh(5, now)
    kept = usage.history(30, local(now) + timedelta(minutes=1), name=usage.AGY_HISTORY)
    assert {r.at for r in kept} == {local(now)} and len(kept) == 4
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: "no table here")
    assert not agy._refresh(5, now + timedelta(hours=1))
    assert len(usage.history(30, local(now) + timedelta(hours=2), name=usage.AGY_HISTORY)) == 4  # nothing kept for it


def test_a_history_that_cannot_be_written_does_not_fail_the_read(config, monkeypatch):
    monkeypatch.setattr(usage, "config_dir", lambda: config / "file-not-folder" / "x")
    (config / "file-not-folder").write_text("a file where the folder should be", encoding="utf-8")
    agy._keep_reading(table())  # usage.record swallows the OSError: a point on a chart is not worth a failed pick


def test_a_label_is_split_into_its_cli_and_its_name():
    assert usage.split_label("session") == ("claude", "session") and usage.split_label("week Fable") == ("claude", "week Fable")
    assert usage.split_label("codex 5h") == ("codex", "5h")
    assert usage.split_label("agy Gemini models 5h") == ("agy", "Gemini models 5h")
    assert usage.split_label("agyx") == ("claude", "agyx") and usage.split_label("codexx 5") == ("claude", "codexx 5")


def test_an_old_reading_says_how_old_it_is_and_a_recent_one_nothing():
    now = datetime(2026, 12, 2, 12, 0)
    assert read_words(usage.Reading(now - timedelta(hours=1, minutes=59), "session", 5, None), now) == ""
    assert read_words(usage.Reading(now - timedelta(hours=2), "session", 5, None), now) == ""  # the edge: still recent
    assert read_words(usage.Reading(now - timedelta(hours=2, seconds=1), "session", 5, None), now) == "read 09:59"
    assert read_words(usage.Reading(now - timedelta(days=9), "agy x", 5, None), now) == "read 9d ago"


def test_the_status_line_files_are_what_latest_returns(config):
    folder = config / agystatus.DIR
    folder.mkdir()
    (folder / "c1.json").write_text(json.dumps({"saved_at": 1000.0, "fields": {
        "quota": {"gemini": {"remaining_fraction": 0.4}}}}), encoding="utf-8")
    got = agy.status_limits()
    assert got[0] == datetime.fromtimestamp(1000.0) and [(lim.label, lim.percent) for lim in got[1]] == [("agy gemini", 60)]
