"""Two processes that change one file at the same moment lose nothing: agy's quota notes, the reports, agy's own settings."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tabmancer import agy, agyplugin, agystatus, config, report

NEON, HYDROGEN = agy.DEFAULT_CHAIN
TABLE = "Gemini Models\tWeekly Limit Remaining\t54%\t2099-01-01T00:00:00Z\n"
ROUNDS = 40
WRITER = """
import sys, time
from datetime import date, datetime, timedelta
from pathlib import Path
from tabmancer import agy, agyplugin, agystatus, config, report, summarize, tokens
from tabmancer.sessions import Session
who, start, what, home = sys.argv[1], float(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
config.BUSY_TRIES = config.UI_TRIES = 800  # a slow machine: what is tried here is that nothing is lost, not how long one waits
agy.home = lambda: home
agy._run_usage = lambda timeout: "Gemini Models\\tWeekly Limit Remaining\\t54%\\t2099-01-01T00:00:00Z\\n"
agy._keep_reading = lambda data: None
summarize.ask = lambda *args, **named: "# Done"

def note(n):
    assert agy.note_out_of_quota(f"gemini-{who}-{n}") is not False

def usage(n):
    agy._refresh(1, None)

def write(n):
    cwd = f"C:/work/{who}{n}"
    one = Session(session_id=f"{who}{n}", path=None, cwd=cwd, last_active=datetime.now(), title="t", first_prompt="p")
    week = tokens.Report(date.today() - timedelta(days=6), 7)
    report.write({one.session_id: one}, week, summaries={}, project=report.folder_key(cwd))

def allow(n):
    agyplugin.TEAM_TOOLS = (f"tool{n}",)
    agyplugin.allow_tools()

def line(n):
    agystatus.wrapper = lambda: f"python -m {agystatus.MARK} {n}"
    done, said = agystatus.install()
    assert done, said

while time.time() < start:
    pass
for n in range(int(sys.argv[5])):
    globals()[what](n)
"""


def at_once(home: Path, *what: str) -> None:
    source = str(Path(config.__file__).parent.parent)
    env = os.environ | {"PYTHONPATH": os.pathsep.join([source, *filter(None, [os.environ.get("PYTHONPATH")])])}
    start = str(time.time() + 2.5)  # both are there by then, and begin at once
    writers = [subprocess.Popen([sys.executable, "-c", WRITER, who, start, one, str(home), str(ROUNDS)], env=env)
               for who, one in zip("ab", what, strict=True)]
    assert [one.wait(timeout=90) for one in writers] == [0, 0]
    assert not list(config.config_dir().glob("*.lock"))


def test_two_that_note_models_out_of_quota_keep_both(tmp_path):
    at_once(tmp_path, "note", "note")
    assert set(agy.load_quota()["out"]) == {f"gemini-{who}-{n}" for who in "ab" for n in range(ROUNDS)}


def test_a_note_and_a_reading_of_the_quota_keep_both(tmp_path):
    at_once(tmp_path, "note", "usage")
    saved = agy.load_quota()
    assert set(saved["out"]) == {f"gemini-a-{n}" for n in range(ROUNDS)} and saved["rows"] and saved["read_at"]


def test_two_that_write_reports_keep_both(tmp_path):
    at_once(tmp_path, "write", "write")
    assert {entry["period"] for entry in report.every()} == {
        f"7:{report.folder_key(f'C:/work/{who}{n}')}" for who in "ab" for n in range(ROUNDS)}


def test_the_plugin_and_the_status_line_both_reach_agys_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    agyplugin._write_settings({"theme": "his"})
    at_once(tmp_path, "allow", "line")
    saved = agyplugin._read_settings()
    assert saved["theme"] == "his" and saved["statusLine"]["command"].endswith(f" {ROUNDS - 1}")
    assert saved["permissions"]["allow"] == [agyplugin.allow_entry(f"tool{n}") for n in range(ROUNDS)]


def test_a_model_noted_out_while_agy_is_asked_stays_noted(monkeypatch):
    """The table is older than the note, whatever it says of the model; one that was there before it is judged by it."""
    argon, soon = "gemini-4-argon-high", datetime.now(timezone.utc) + timedelta(hours=2)
    table = TABLE + "Gemini 4 Argon\tGemini 4 Argon Weekly Limit\t12%\t2099-01-01T00:00:00Z\n"

    def asked(timeout):
        assert not list(config.config_dir().glob("*.lock"))  # seconds: nobody is kept waiting
        agy.note_out_of_quota(NEON, soon)
        agy.note_out_of_quota(argon, soon)
        return table

    monkeypatch.setattr(agy, "_run_usage", asked)
    assert agy._refresh(1, None) and set(agy.load_quota()["out"]) == {NEON, argon}
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: table)
    assert agy._refresh(1, None) and set(agy.load_quota()["out"]) == {NEON}


def test_what_another_one_holds_up_is_left_and_tried_again(monkeypatch):
    agy._noted_limits.clear()
    monkeypatch.setattr(config.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: TABLE)
    back = datetime.now() + timedelta(hours=1)
    assert agy.note_out_of_quota(HYDROGEN)
    before = agy.load_quota()
    with config.locked(agy.QUOTA_FILE):
        agy._note_limit_once(NEON, back)
        assert not agy.note_out_of_quota(NEON) and not agy._refresh(1, None)
    assert agy.load_quota() == before
    agy._note_limit_once(NEON, back)  # the next look at the session
    assert set(agy.load_quota()["out"]) == {NEON, HYDROGEN}
    agy._noted_limits.clear()


def test_a_report_or_a_status_line_held_up_changes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(config.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(agy, "home", lambda: tmp_path)
    assert report._keep("7", {"text": "one"})
    with config.locked(report.FILE):
        assert not report._keep("7", {"text": "two"})
    assert config.read_json(report.FILE) == {"7": {"text": "one"}}
    with agyplugin.settings_lock():
        for act in (agystatus.install, agystatus.remove):
            done, said = act()
            assert not done and said.startswith("not changed: another tabmancer")
        with pytest.raises(config.Busy):
            agyplugin.allow_tools()
    assert not agystatus.settings_file().exists()


def test_a_saved_report_is_never_written_over(tmp_path):
    whole = {"text": "# All\n", "first": "2026-10-10", "last": "2026-10-16"}
    first = report.save(whole, folder=tmp_path)
    assert report.save(whole, folder=tmp_path) == first  # the same words: the same file
    other = report.save(whole | {"text": "# Only api\n"}, folder=tmp_path)
    assert other.name == "tabmancer-report-2026-10-10-to-2026-10-16-2.md"
    assert first.read_text(encoding="utf-8") == "# All\n" and other.read_text(encoding="utf-8") == "# Only api\n"
