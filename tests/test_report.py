"""The written report: what Claude is shown, the numbers, the cache, the screen and the command."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from tabmancer import report, summarize
from tabmancer import tokens as T
from tabmancer.sessions import Session, Status


def session(sid, cwd, days_ago=0, **extra):
    fields = {"title": f"Work on {sid}", "first_prompt": f"start {sid}", "last_prompt": f"finish {sid}",
              "last_reply": f"Finished {sid}.", "files": ["src/app.py"], "status": Status.DONE,
              "lines_added": 10, "lines_removed": 2}
    fields.update(extra)
    return Session(session_id=sid, path=None, cwd=cwd, last_active=datetime.now() - timedelta(days=days_ago),
                   **fields)


def test_the_digest_groups_the_periods_sessions_by_project():
    first = date.today() - timedelta(days=6)
    sessions = [session("a1", "C:/work/api"), session("a2", "C:/work/api", days_ago=1),
                session("w1", "C:/work/web", days_ago=2), session("old", "C:/work/web", days_ago=30)]
    text = report.digest(sessions, first, date.today(), {"a2": {"summary": "Added rate limits.", "size": 0},
                                                         "w1": {"summary": "Began the page.", "size": 5}})
    assert text.index("# Project api") < text.index("# Project web")  # most sessions first
    assert "start a1" in text and "finish a1" in text and "Finished a1." in text
    assert "summary: Added rate limits." in text and "Finished a2." not in text  # a summary of it as it is wins
    # One written before the latest work (the transcript has grown since): the last reply, and the summary as older.
    assert "Finished w1." in text and "summary, written before the latest work: Began the page." in text
    assert "files: src/app.py" in text and "lines: +10 -2" in text
    assert "old" not in text  # before the period


def reply(message_id, moment, cwd):
    return {"type": "assistant", "cwd": cwd, "timestamp": moment.astimezone(timezone.utc).isoformat(),
            "message": {"id": message_id, "model": "claude-opus-5-5", "content": [{"type": "text", "text": "ok"}],
                        "usage": {"input_tokens": 1, "cache_creation_input_tokens": 0,
                                  "cache_read_input_tokens": 1000, "output_tokens": 50}}}


@pytest.fixture
def week(tmp_path, monkeypatch):
    """Two sessions with transcripts (for the numbers), and the session list that goes with them."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    folder = tmp_path / "claude" / "projects" / "demo"
    folder.mkdir(parents=True)
    now = datetime.now().replace(microsecond=0)
    for sid, cwd in (("a1", "C:/work/api"), ("w1", "C:/work/web")):
        lines = [reply(f"{sid}-1", now - timedelta(minutes=10), cwd), reply(f"{sid}-2", now - timedelta(minutes=8), cwd)]
        (folder / f"{sid}.jsonl").write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in lines),
                                             encoding="utf-8")
    sessions = {"a1": session("a1", "C:/work/api"), "w1": session("w1", "C:/work/web")}
    return sessions, T.collect(7)


def test_the_numbers_come_from_the_stats(week):
    sessions, stats_report = week
    table = report.numbers(stats_report, sessions)
    assert "| api | 1 | 3m |" in table and "| web | 1 | 3m |" in table
    lines = table.splitlines()
    assert lines[-3].startswith("| **All** | **2** |") and lines[-1].startswith("_Projects worked on side by side")


def test_writing_is_one_call_cached_until_the_sessions_change(week, monkeypatch):
    sessions, stats_report = week
    calls = []

    def ask(prompt, model, timeout=180):
        calls.append(prompt)
        return "A good week.\n\n## api\n- Rate limits done."

    monkeypatch.setattr(summarize, "ask", ask)
    entry = report.write(sessions, stats_report, summaries={})
    assert entry["text"].startswith("# ")  # the model wrote no heading, so the dates are one
    assert "## api\n- Rate limits done." in entry["text"]
    assert "## Numbers" in entry["text"]  # the model left the table out: ours goes in
    assert report.INSTRUCTIONS in calls[0] and "start a1" in calls[0] and "| api | 1 |" in calls[0]
    assert report.write(sessions, stats_report, summaries={}) == entry and len(calls) == 1
    assert report.latest(7)["key"] == entry["key"]
    assert report.key_for(list(sessions.values()), stats_report, {}) == entry["key"]
    sessions["a1"].last_prompt = "one more thing"
    report.write(sessions, stats_report, summaries={})
    assert len(calls) == 2


def test_a_table_the_model_copied_faithfully_is_kept():
    table = ("| Project | Sessions | Time at work | Tokens | Output |\n|---|---:|---:|---:|---:|\n"
             "| api | 1 | 3m | 2.1k | 100 |\n| **All** | **1** | **3m** | **2.1k** | **100** |")
    translated = ("# Hafta\n\n## Sayılar\n\n| Proje | Oturum | Çalışma | Token | Çıktı |\n|---|---|---|---|---|\n"
                  "| api | 1 | 3m | 2.1k | 100 |\n| All | 1 | 3m | 2.1k | 100 |")
    assert report.has_numbers(translated, table)
    assert not report.has_numbers(translated.replace("2.1k", "2.2k"), table)  # a changed number
    assert not report.has_numbers("# Hafta\n\nno table", table)


def test_nothing_to_report_is_an_error(week, monkeypatch):
    _, stats_report = week
    with pytest.raises(summarize.SummaryError):
        report.write({"x": session("x", "C:/work/api", days_ago=30)}, stats_report, summaries={})


def test_the_report_is_saved_as_markdown(tmp_path):
    entry = {"text": "# Work report\n", "first": "2026-10-10", "last": "2026-10-16"}
    path = report.save(entry, folder=tmp_path)
    assert path.name == "tabmancer-report-2026-10-10-to-2026-10-16.md"
    assert path.read_text(encoding="utf-8") == "# Work report\n"


def test_report_command(week, monkeypatch, capsys, tmp_path):
    from tabmancer import cli

    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180: "## demo\n- Shipped it.")
    monkeypatch.setattr(cli, "find_sessions", lambda days, quick=False: list(week[0].values()))
    monkeypatch.setattr(report, "save", lambda entry: tmp_path / "r.md")
    cli.main(["report", "--save"])
    captured = capsys.readouterr()
    assert "- Shipped it." in captured.out and "r.md" in captured.err
    assert "last 7 days" in captured.err  # a week unless --days says otherwise


def test_all_time_and_project_scoped_report_cache(week, monkeypatch):
    sessions, _stats_report = week
    whole_day1 = T.Report(date.today() - timedelta(days=19), 20, whole=True)
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180: "# Summary\n- Done.")
    all_entry = report.write(sessions, whole_day1, summaries={})
    assert report.latest_for(whole_day1.days + 1, whole=True) == all_entry  # stable "all" key across days
    api_entry = report.write(sessions, whole_day1, summaries={}, project=report.folder_key("C:/work/api"))
    assert "a1" in api_entry["text"] or report.latest_for(20, whole=True, project=report.folder_key("C:/work/api")) == api_entry
    assert report.latest_for(20, whole=True) == all_entry  # scoped entry doesn't clobber global "all" entry


def test_a_newer_report_keeps_the_one_before_it(week, monkeypatch):
    sessions, stats_report = week
    said = iter(["# One\n\nFirst.", "# Two\n\nSecond.", "# Api\n\nOnly it."])
    monkeypatch.setattr(summarize, "ask", lambda *_a, **_k: next(said))
    clock = iter(datetime(2026, 12, 20, 9, n) for n in range(9))

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(clock)

    monkeypatch.setattr(report, "datetime", Clock)
    one = report.write(sessions, stats_report, summaries={})
    sessions["a1"].last_prompt = "one more thing"
    two = report.write(sessions, stats_report, summaries={})
    api = report.write(sessions, stats_report, summaries={}, project=report.folder_key("C:/work/api"))
    assert [(e["text"], e["period"]) for e in report.every()] == [
        (api["text"], f"7:{report.folder_key('C:/work/api')}"), (two["text"], "7"), (one["text"], "7")]
    assert report.latest(7) == two  # the latest is found as before


def test_every_report_skips_what_is_no_report(tmp_path):
    from tabmancer.config import write_json

    good = {"text": "# x\n", "at": "2026-12-01T09:00:00", "first": "2026-11-01", "last": "2026-11-30", "key": "k", "days": 30}
    write_json(report.FILE, {"30": good, "7": {"text": ""}, "14": "broken", report.EARLIER: [None, {"text": "no dates"}]})
    assert [e["period"] for e in report.every()] == ["30"]


def test_the_table_is_read_back_from_the_report_as_it_was_written(week):
    sessions, stats_report = week
    text = "# Week\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## Zahlen\n\n" + report.numbers(stats_report, sessions)
    header, rows = report.table_of(text.replace("| Project |", "| Projekt |"))
    assert header[0] == "Projekt" and [row[0] for row in rows] == ["api", "web", "All"]
    assert rows[0][1:3] == ["1", "3m"] and all(len(row) == 5 for row in rows)
    assert report.table_of("# Nothing") == ([], [])


def test_the_reports_kept_are_not_saved_over_while_their_file_is_held(week, monkeypatch):
    sessions, stats_report = week
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180: "## demo\n- Shipped it.")
    report.write(sessions, stats_report, summaries={})
    before = report.every()
    sessions["a1"].last_prompt = "one more thing"
    with monkeypatch.context() as held:
        held.setattr("tabmancer.config.read_json", lambda *_a, **_k: None)
        assert "- Shipped it." in report.write(sessions, stats_report, summaries={})["text"]
    assert report.every() == before
