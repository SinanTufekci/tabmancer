"""The stats across CLIs: an Antigravity conversation counted once with the subagents it started, in the
folder it works in (tokens.py reads agy's conversation index for that). Fixtures only: made-up
conversations in a made-up agy home, never the real ~/.gemini."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tabmancer import agy, clis, stats
from tabmancer import tokens as T

TOP = "11111111-0000-4000-8000-000000000001"
KID = "22222222-0000-4000-8000-000000000002"
GRANDKID = "33333333-0000-4000-8000-000000000003"
OTHER = "44444444-0000-4000-8000-000000000004"


def index(home: Path, *rows: tuple[str, str, int, str]) -> None:
    """agy's index: a row per (conversation, its parent, its depth, its workspace folder), modified now."""
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / agy.INDEX)
    con.execute("CREATE TABLE conversation_summaries (conversation_id text, title text, preview text, "
                "step_count integer, last_modified_time datetime, workspace_uris text, status text, "
                "nesting_depth integer, not_fully_idle numeric, killed numeric, parent_conversation_id text)")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.0000000+00:00")
    con.executemany("INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    [(sid, "work", "work", 3, now,
                      json.dumps([f"file:///{folder.lstrip('/')}"]) if folder else "",
                      "CASCADE_RUN_STATUS_IDLE", depth, 0, 0, parent) for sid, parent, depth, folder in rows])
    con.commit()
    con.close()


def transcript(home: Path, sid: str, steps: int, tool: str = "run_command", output: int = 10) -> None:
    path = home / "brain" / sid / ".system_generated" / "logs" / "transcript.jsonl"
    path.parent.mkdir(parents=True)
    moment = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
    records = [{"type": "PLANNER_RESPONSE", "step_index": n, "created_at": moment, "model": "gemini-4-neon-high",
                "input_tokens": 100, "cache_read_tokens": 900, "output_tokens": output,
                "tool_calls": [{"name": tool, "args": {}}]} for n in range(steps)]
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


@pytest.fixture
def agy_home(tmp_path, monkeypatch):
    home = tmp_path / "agy"
    monkeypatch.setattr(agy, "home", lambda: home)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    clis.set_enabled(["claude", "agy"])
    return home


def test_a_nested_conversation_belongs_to_the_one_that_started_it_and_has_its_folder():
    rows = [{"conversation_id": TOP, "parent_conversation_id": "", "workspace_uris": '["file:///C:/work/parts"]'},
            {"conversation_id": KID, "parent_conversation_id": TOP, "workspace_uris": ""},
            {"conversation_id": GRANDKID, "parent_conversation_id": KID, "workspace_uris": ""},
            {"conversation_id": OTHER, "parent_conversation_id": None, "workspace_uris": '["file:///C:/work/api"]'}]
    found = agy.lineage(rows)
    folder = agy._folder('["file:///C:/work/parts"]')
    assert folder.replace("\\", "/").endswith("work/parts")
    assert found[TOP] == (TOP, folder)
    assert found[KID] == (TOP, folder) and found[GRANDKID] == (TOP, folder)  # through its parent's parent
    assert found[OTHER][0] == OTHER and found[OTHER][1].replace("\\", "/").endswith("work/api")


def test_a_nested_conversation_keeps_its_own_folder_when_its_parent_has_none():
    rows = [{"conversation_id": TOP, "parent_conversation_id": "", "workspace_uris": ""},
            {"conversation_id": KID, "parent_conversation_id": TOP, "workspace_uris": '["file:///C:/work/api"]'}]
    found = agy.lineage(rows)
    assert found[KID][0] == TOP and found[KID][1].replace("\\", "/").endswith("work/api")
    assert found[TOP] == (TOP, "")


def test_a_nested_conversation_whose_parent_is_unknown_or_loops_stands_for_itself():
    lone = [{"conversation_id": KID, "parent_conversation_id": "gone", "workspace_uris": '["file:///C:/work/x"]'}]
    assert agy.lineage(lone)[KID][0] == KID
    loop = [{"conversation_id": TOP, "parent_conversation_id": KID, "workspace_uris": ""},
            {"conversation_id": KID, "parent_conversation_id": TOP, "workspace_uris": ""}]
    assert set(agy.lineage(loop)) == {TOP, KID}  # ends, whichever it settles on
    selfish = [{"conversation_id": TOP, "parent_conversation_id": TOP, "workspace_uris": ""}]
    assert agy.lineage(selfish)[TOP][0] == TOP
    assert agy.lineage([]) == {} and agy.lineage([{"conversation_id": "", "workspace_uris": ""}]) == {}


def test_a_nested_conversations_tokens_count_for_its_parent_in_the_parents_project(agy_home, tmp_path):
    index(agy_home, (TOP, "", 0, "C:/work/parts"), (KID, TOP, 1, ""), (OTHER, "", 0, "C:/work/api"))
    transcript(agy_home, TOP, 2)
    transcript(agy_home, KID, 3, tool="replace_file_content")
    transcript(agy_home, OTHER, 1)
    report = T.collect(14)
    assert set(report.per_session()) == {TOP, OTHER}  # the subagent is not a session of its own
    assert report.session(TOP).output == 50 and report.session(TOP).total == 5 * 1010
    assert {report.clis[TOP], report.clis[OTHER]} == {"agy"}
    assert report.folders[TOP].replace("\\", "/").endswith("work/parts")
    assert report.folders[OTHER].replace("\\", "/").endswith("work/api")
    assert stats.session_count(report) == 2
    assert {row["project"]: row["sessions"] for row in stats.per_project(report, {})} == {"parts": 1, "api": 1}
    assert dict(stats.tools(report)) == {"run_command": 3, "replace_file_content": 3}  # the child's tools are in too


def test_agys_index_is_not_read_when_no_agy_session_is_in_the_window(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(agy, "lineage", lambda rows=None: pytest.fail("the index was read for nothing"))
    assert T._agy_family({"x": {"cli": "claude"}}) == {} and T._agy_family({}) == {}


def test_a_broken_index_leaves_the_sessions_as_they_are(agy_home, monkeypatch):
    transcript(agy_home, TOP, 1)
    (agy_home / agy.INDEX).write_text("not a database", encoding="utf-8")
    report = T.collect(14)
    assert set(report.per_session()) == {TOP} and report.folders.get(TOP, "") == ""


def test_an_index_that_cannot_be_opened_leaves_the_sessions_as_they_are(agy_home, monkeypatch):
    transcript(agy_home, TOP, 1)

    def fail(rows=None):
        raise OSError("locked")

    monkeypatch.setattr(agy, "lineage", fail)
    assert set(T.collect(14).per_session()) == {TOP}


def test_with_only_claude_on_agys_conversations_are_not_counted(agy_home, monkeypatch):
    index(agy_home, (TOP, "", 0, "C:/work/parts"))
    transcript(agy_home, TOP, 1)
    clis.set_enabled(["claude"])
    assert T.collect(14).per_session() == {}


# --- the three CLIs side by side -------------------------------------------------------------------------

CODEX = "55555555-0000-4000-8000-000000000005"


def mixed(tmp_path, monkeypatch, agy_home, codex=True):
    """A Claude Code session, an Antigravity one (with a subagent) and a Codex one, all today."""
    from datetime import date

    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    clis.set_enabled(["claude", "agy", "codex"] if codex else ["claude", "agy"])
    stamp = (datetime.now(timezone.utc) - timedelta(minutes=40)).isoformat().replace("+00:00", "Z")
    folder = tmp_path / "claude" / "projects" / "C--work-site"
    folder.mkdir(parents=True)
    records = [{"type": "assistant", "cwd": "C:/work/site", "timestamp": stamp,
                "message": {"id": f"m{n}", "model": "claude-opus-5-5", "role": "assistant",
                            "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}],
                            "usage": {"input_tokens": 10, "cache_creation_input_tokens": 0,
                                      "cache_read_input_tokens": 9000, "output_tokens": 90}}} for n in range(4)]
    (folder / "ccc.jsonl").write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records),
                                      encoding="utf-8")
    index(agy_home, (TOP, "", 0, "C:/work/parts"), (KID, TOP, 1, ""))
    transcript(agy_home, TOP, 2)
    transcript(agy_home, KID, 1, tool="replace_file_content")
    if codex:
        day = date.today()
        rollout = tmp_path / "codex" / "sessions" / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}"
        rollout.mkdir(parents=True)
        lines = [{"timestamp": stamp, "type": "session_meta", "payload": {"id": CODEX, "cwd": "C:/work/api"}},
                 {"timestamp": stamp, "type": "turn_context", "payload": {"model": "gpt-5.5"}},
                 {"timestamp": stamp, "type": "event_msg", "payload": {"type": "token_count", "info": {
                     "total_token_usage": {"input_tokens": 2000, "cached_input_tokens": 1500, "output_tokens": 60}}}},
                 {"timestamp": stamp, "type": "response_item",
                  "payload": {"type": "custom_tool_call", "name": "apply_patch", "input": "*** Update File: a.py\n"}}]
        (rollout / f"rollout-{day:%Y-%m-%d}T10-00-00-{CODEX}.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in lines), encoding="utf-8")
    return T.collect(14)


def card(parts, title):
    return next((part for part in parts if getattr(part, "title", "") == title), None)


def test_the_stats_split_by_cli_with_each_ones_tokens_sessions_and_time(agy_home, tmp_path, monkeypatch):
    report = mixed(tmp_path, monkeypatch, agy_home)
    rows = {row["cli"]: row for row in stats.per_cli(report)}
    assert set(rows) == {"claude", "agy", "codex"}
    assert rows["claude"]["tokens"].total == 4 * 9100 and rows["claude"]["sessions"] == 1
    assert rows["agy"]["tokens"].total == 3 * 1010 and rows["agy"]["sessions"] == 1  # the subagent folded in
    assert rows["codex"]["tokens"].total == 2060 and rows["codex"]["sessions"] == 1
    assert [row["cli"] for row in stats.per_cli(report)] == ["claude", "agy", "codex"]  # most tokens first
    assert all(row["seconds"] > 0 for row in rows.values())  # each one's own time at work
    assert sum(row["tokens"].total for row in rows.values()) == report.total().total
    assert sum(row["sessions"] for row in rows.values()) == stats.session_count(report)
    assert stats.cli_of("nobody", report) == "claude"  # a session the report's map does not know is Claude Code's


def test_one_cli_alone_is_not_split_anywhere(agy_home, tmp_path, monkeypatch):
    from tabmancer import statstext

    report = mixed(tmp_path, monkeypatch, agy_home, codex=False)
    assert len(stats.per_cli(report)) == 2
    clis.set_enabled(["claude"])
    only = T.collect(14)
    assert [row["cli"] for row in stats.per_cli(only)] == ["claude"]
    for part in (statstext.overview_parts, statstext.tokens_parts, statstext.work_parts, statstext.tools_parts):
        assert card(part(only, {}, "#fff", cli_split=True), "BY CLI") is None
    assert "Each CLI's own tools" not in statstext.tools_parts(only, {}, "#fff", cli_split=True)[1].plain


def test_the_overview_tokens_and_work_tabs_carry_a_by_cli_card_when_there_are_several(agy_home, tmp_path,
                                                                                     monkeypatch):
    from tabmancer import statstext

    report = mixed(tmp_path, monkeypatch, agy_home)
    over = card(statstext.overview_parts(report, {}, "#fff", cli_split=True), "BY CLI")
    assert over is not None and over.half
    chart = over.body[0]
    assert [str(label) for label in chart.labels] == ["Claude Code", "Antigravity", "Codex"]
    assert chart.values == [36400, 3030, 2060]
    share, amount, words = chart.figures[1]
    assert (share, amount) == ("7%", "3k") and words.plain.startswith("1 session · ")
    assert chart.figures[0][0] == "88%"
    tokens_card = card(statstext.tokens_parts(report, {}, "#fff", cli_split=True), "BY CLI")
    assert [str(label) for label in tokens_card.body[0].labels] == ["Claude Code", "Antigravity", "Codex"]
    work = card(statstext.work_parts(report, {}, "#fff", cli_split=True), "BY CLI")
    assert work is not None and all(value > 0 for value in work.body[0].values)
    assert statstext.cli_notes(report) == []  # no kept days: nothing to say


def test_the_by_cli_card_says_the_kept_days_are_not_split(agy_home, tmp_path, monkeypatch):
    from datetime import date

    from tabmancer import statstext
    from tabmancer.tokens import Day

    report = mixed(tmp_path, monkeypatch, agy_home)
    report.archive[date.today().toordinal() - 20] = Day()
    notes = statstext.cli_notes(report)
    assert len(notes) == 1 and "not split by CLI" in notes[0].plain
    over = card(statstext.overview_parts(report, {}, "#fff", cli_split=True), "BY CLI")
    assert any("not split by CLI" in str(item) for item in over.body[1:])


def test_a_share_under_one_percent_says_so_and_none_says_nothing():
    from tabmancer import statstext

    assert statstext._share(37, 100_000) == "<1%" and statstext._share(0, 100) == "0%"
    assert statstext._share(1, 100) == "1%" and statstext._share(50, 100) == "50%" and statstext._share(1, 0) == "\u2013"


def test_the_week_against_the_last_keeps_each_figure_with_its_change(agy_home, tmp_path, monkeypatch):
    from rich.table import Table

    from tabmancer import statstext

    report = mixed(tmp_path, monkeypatch, agy_home)
    parts = statstext.tokens_parts(report, {}, "#fff", cli_split=True)
    at = next(i for i, p in enumerate(parts) if "This week against" in getattr(p, "plain", ""))
    line = parts[at + 1]  # under the words
    assert isinstance(line, Table) and len(line.columns) == 4  # a cell for each of the four figures
    cells = [str(column._cells[0]) for column in line.columns]
    assert cells[3].startswith("sessions ") and cells[3].endswith(")") and "(" in cells[0]


def test_a_long_tool_name_is_cut_but_the_cli_after_it_never_is():
    from tabmancer import statstext

    long = "multi_replace_file_content_with_a_very_long_name_indeed"
    assert statstext._tool_words(f"{long} · Antigravity") == f"{long[:36]} · Antigravity"
    assert statstext._tool_words("replace_file_content · Antigravity") == "replace_file_content · Antigravity"
    assert statstext._tool_words(long) == long[:36] and statstext._tool_words("Bash") == "Bash"


def test_tools_of_several_clis_are_listed_with_their_cli_and_claudes_as_they_are(agy_home, tmp_path, monkeypatch):
    from tabmancer import statstext

    report = mixed(tmp_path, monkeypatch, agy_home)
    assert dict(stats.tools(report)) == {"Bash": 4, "run_command": 2, "replace_file_content": 1, "apply_patch": 1}
    tagged = dict(stats.tools(report, tagged=True))
    assert tagged == {"Bash": 4, "run_command · Antigravity": 2, "replace_file_content · Antigravity": 1,
                      "apply_patch · Codex": 1}
    assert stats.tool_label("Bash", "claude") == "Bash" and stats.tool_label("x", "weird") == "x · weird"
    parts = statstext.tools_parts(report, {}, "#fff", cli_split=True)
    labels = [str(label) for label in card(parts, "TOOLS").body[0].labels]
    assert "run_command · Antigravity" in labels and "replace_file_content · Antigravity" in labels  # not cut short
    assert "Each CLI's own tools are marked with it" in parts[1].plain


def test_a_kept_days_tools_stay_unmarked_among_marked_ones(agy_home, tmp_path, monkeypatch):
    from datetime import date

    from tabmancer.tokens import Day

    report = mixed(tmp_path, monkeypatch, agy_home)
    report.archive[date.today().toordinal() - 1] = Day(tools={"mcp__kicad__run_drc": 3, "Bash": 2})
    tagged = dict(stats.tools(report, tagged=True))
    assert tagged["kicad (MCP)"] == 3 and tagged["Bash"] == 6  # added to Claude Code's, not marked


def test_lines_changed_says_which_clis_keep_no_such_count(agy_home, tmp_path, monkeypatch):
    from tabmancer import statstext
    from tabmancer.sessions import Session

    report = mixed(tmp_path, monkeypatch, agy_home)
    sessions = {"ccc": Session(session_id="ccc", path=None, cwd="C:/work/site", lines_added=5, lines_removed=1)}
    lines = card(statstext.tools_parts(report, sessions, "#fff", cli_split=True), "LINES CHANGED")
    assert lines is not None and "Antigravity and Codex keep no such count" in str(lines.body[-1])
    clis.set_enabled(["claude"])
    alone = card(statstext.tools_parts(T.collect(14), sessions, "#fff"), "LINES CHANGED")
    assert alone is not None and "keep no such count" not in str(alone.body[-1])


def test_session_tables_get_a_cli_column_only_when_several_clis_are_listed(agy_home, tmp_path, monkeypatch):
    from tabmancer import statstext

    report = mixed(tmp_path, monkeypatch, agy_home)
    top = card(statstext.tokens_parts(report, {}, "#fff", cli_split=True), "TOP SESSIONS").body[0]
    assert len(top.columns) == 5
    assert [str(cell) for cell in top.columns[0].cells] == ["Claude Code", "Antigravity", "Codex"]
    longest = card(statstext.work_parts(report, {}, "#fff", cli_split=True), "LONGEST SESSIONS").body[0]
    assert len(longest.columns) == 4
    assert {str(cell) for cell in longest.columns[0].cells} <= {"Claude Code", "Antigravity", "Codex"}
    clis.set_enabled(["claude"])
    one = T.collect(14)
    assert len(card(statstext.tokens_parts(one, {}, "#fff", cli_split=True), "TOP SESSIONS").body[0].columns) == 4


def test_the_export_lists_the_clis(agy_home, tmp_path, monkeypatch):
    report = mixed(tmp_path, monkeypatch, agy_home)
    data = stats.export(report, {})
    assert [row["cli"] for row in data["clis"]] == ["claude", "agy", "codex"]
    assert data["clis"][1]["sessions"] == 1 and data["clis"][1]["total"] == 3 * 1010
    assert {row["cli"] for row in data["sessions"]} == {"claude", "agy", "codex"}


def test_the_terminals_stats_stay_as_they_were_without_the_split(agy_home, tmp_path, monkeypatch):
    from tabmancer import statsmodel

    report = mixed(tmp_path, monkeypatch, agy_home)
    plain = statsmodel.tab_parts(report, {}, None, "", "#fff")  # the terminal's call: no cli_split
    for name, parts in plain.items():
        assert card(parts, "BY CLI") is None, name
    tools = plain["tools"]
    assert "run_command" in [str(label) for label in card(tools, "TOOLS").body[0].labels]
    assert "Each CLI's own tools" not in tools[1].plain
    top = card(plain["tokens"], "TOP SESSIONS").body[0]
    assert len(top.columns) == 4  # no CLI column
    split = statsmodel.tab_parts(report, {}, None, "", "#fff", True)
    assert all(card(split[name], "BY CLI") is not None for name in ("overview", "tokens", "work"))
    assert "run_command · Antigravity" in [str(label) for label in card(split["tools"], "TOOLS").body[0].labels]
