"""Token counts from transcript usage records: each reply once, read incrementally."""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from tabmancer import tokens as T


def stamp(days_ago: int = 0) -> str:
    moment = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return moment.isoformat().replace("+00:00", "Z")


def reply(message_id: str, output: int = 10, read: int = 1000, days_ago: int = 0, model="claude-opus-5-5"):
    return {"type": "assistant", "cwd": "C:/work/demo", "timestamp": stamp(days_ago),
            "message": {"id": message_id, "model": model, "role": "assistant",
                        "content": [{"type": "text", "text": "ok"}],
                        "usage": {"input_tokens": 2, "cache_creation_input_tokens": 50,
                                  "cache_read_input_tokens": read, "output_tokens": output}}}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    (tmp_path / "projects" / "C--work-demo").mkdir(parents=True)
    return tmp_path


def write(home, name, records, mode="w", end="\n"):
    path = home / "projects" / "C--work-demo" / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, encoding="utf-8") as f:
        f.write("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + end)
    return path


def test_a_reply_split_over_records_counts_once(home):
    write(home, "s1", [reply("msg_a"), reply("msg_a"), reply("msg_b", output=5)])
    use = T.collect(14).session("s1")
    assert use.output == 15 and use.cache_read == 2000 and use.input == 4 and use.cache_write == 100
    assert use.total == 15 + 2000 + 4 + 100


def test_a_fork_does_not_count_its_copied_history_again(home):
    write(home, "parent", [reply("msg_a"), reply("msg_b")])
    time.sleep(0.05)  # the fork is created later
    write(home, "fork", [reply("msg_a"), reply("msg_b"), reply("msg_c", output=7)])
    report = T.collect(14)
    assert report.session("parent").output == 20
    assert report.session("fork").output == 7  # only what the fork itself added
    assert report.total().output == 27


def test_only_appended_lines_are_read_again(home, monkeypatch):
    path = write(home, "s1", [reply("msg_a")])
    assert T.collect(14).session("s1").output == 10
    write(home, "s1", [reply("msg_b", output=3)], mode="a", end="")  # no newline: still being written
    assert T.collect(14).session("s1").output == 10
    with path.open("a", encoding="utf-8") as f:
        f.write("\n")
    seen = []
    real = T._scan
    monkeypatch.setattr(T, "_scan", lambda p, entry: (seen.append(entry["offset"]), real(p, entry)))
    assert T.collect(14).session("s1").output == 13
    assert seen and seen[0] > 0  # carried on from where it stopped


def test_a_transcript_rewritten_shorter_is_read_from_the_start(home):
    write(home, "s1", [reply("msg_a"), reply("msg_b"), reply("msg_c")])
    assert T.collect(14).session("s1").output == 30
    write(home, "s1", [reply("msg_z", output=1)])
    assert T.collect(14).session("s1").output == 1


def test_the_window_limits_totals_but_not_a_sessions_whole_life(home):
    write(home, "s1", [reply("msg_old", output=100, days_ago=20), reply("msg_new", output=1)])
    report = T.collect(14)
    assert report.total().output == 1
    assert report.session("s1").output == 101
    assert report.daily()[-1].output == 1 and len(report.daily()) == 14
    assert report.total(last_days=1).output == 1
    assert report.first == date.today() - timedelta(days=13)


def test_subagents_count_for_their_session(home):
    write(home, "s1", [reply("msg_a")])
    write(home, "s1/subagents/agent-x", [dict(reply("msg_sub", output=4, model="claude-haiku-5-5"),
                                              isSidechain=True)])
    report = T.collect(14)
    assert report.session("s1").output == 14
    assert set(report.models) == {"claude-opus-5-5", "claude-haiku-5-5"}
    assert report.folders["s1"] == "C:/work/demo"


def test_odd_records_are_skipped(home):
    path = write(home, "s1", [reply("msg_a"), {"type": "assistant", "message": "not a dict"},
                              {"type": "user", "message": {"usage": {"output_tokens": 9}}},
                              dict(reply("msg_zero"), message={"id": "msg_zero", "usage": {}})])
    with path.open("ab") as f:
        f.write(b'{"type":"assistant","usage" broken\n\x00\x00\n')
    assert T.collect(14).session("s1").output == 10


def test_human_numbers():
    assert [T.human(n) for n in (0, 950, 1000, 1234, 999_960, 5_300_000, 152_000_000, 8_264_000_000)] == \
        ["0", "950", "1k", "1.2k", "1M", "5.3M", "152M", "8.3B"]


# --- in the dashboard and on the command line ---------------------------------------

def test_tokens_command_prints_json(home, capsys):
    from tabmancer.cli import main

    write(home, "s1", [reply("msg_a", output=7)])
    main(["tokens", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["sessions"][0]["session_id"] == "s1" and data["sessions"][0]["output"] == 7
    assert len(data["days"]) == 14 and data["days"][-1]["output"] == 7
    assert data["models"]["claude-opus-5-5"]["total"] == 7 + 1000 + 2 + 50


def test_a_report_from_before_midnight_still_compares_its_weeks():
    # The dashboard open overnight: the report collected yesterday, the stats asked for just after
    # midnight. Counted from today, the week ran past the window's end (IndexError).
    from datetime import date, timedelta

    from tabmancer import tokens

    report = tokens.Report(date.today() - timedelta(days=14), 14)
    assert report.last == date.today() - timedelta(days=1)
    assert report.week_against_last() is not None


def test_spaced_json_and_fallback_keys_without_message_id(home):
    p1 = home / "projects" / "C--work-a" / "agent-1.jsonl"
    p2 = home / "projects" / "C--work-b" / "agent-1.jsonl"
    for p, out in ((p1, 11), (p2, 22)):
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = {"type": "assistant", "cwd": p.parent.name, "timestamp": stamp(),
               "message": {"model": "claude-opus-5-5", "usage": {"output_tokens": out}}}
        p.write_text(json.dumps(rec) + "\n", encoding="utf-8")  # spaced JSON + no message.id or requestId
    report = T.collect(14)
    assert report.total().output == 33


def test_the_cache_is_written_in_parts_as_json_dumps_would_write_it():
    for entries in ({}, {"C:/a \"b\".jsonl": {"rows": [["m1", 1.5, "ölçü", 1, 2]], "cwd": None}, "b": {"offset": 3}}):
        whole = {"format": T.CACHE_FORMAT, "entries": entries}
        assert T._as_json(entries) == json.dumps(whole, ensure_ascii=False)
        assert json.loads(T._as_json(entries)) == whole


def test_a_count_after_another_is_the_same_as_one_from_the_start(home, monkeypatch):
    """What a transcript adds is kept while it does not change: as it grows, is forked, or loses the parent whose
    replies it copied, the report is still that of a count made anew."""
    def anew(days):
        kept = T._parts
        monkeypatch.setattr(T, "_parts", {})
        report = T.collect(days)
        monkeypatch.setattr(T, "_parts", kept)
        return report

    def same():
        for days in (2, 30):
            told, whole = T.collect(days), anew(days)
            assert (told.cells, told.models, told.events, told.folders) == (whole.cells, whole.models, whole.events, whole.folders)
        return told.total().output

    parent = write(home, "parent", [reply("a", days_ago=9), reply("b", model="claude-haiku-5-5")])
    write(home, "other", [reply("x", output=1)])
    assert same() == 21
    part = T._parts[str(parent)]
    time.sleep(0.05)
    write(home, "fork", [reply("a", days_ago=9), reply("b"), reply("c", output=7)])
    assert same() == 28 and T._parts[str(parent)] is part  # not made again
    write(home, "parent", [reply("d", output=3)], mode="a")
    write(home, "fork", [reply("d", output=3), reply("e", output=100)], mode="a")
    assert same() == 131
    parent.unlink()
    assert same() == 1 + 20 + 7 + 3 + 100  # the fork's copies count now
