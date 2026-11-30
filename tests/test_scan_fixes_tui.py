"""The terminal dashboard's part of test_scan_fixes.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from conftest import wait_until

from tabmancer import (
    teams,
)
from tabmancer.launch import Mode
from tabmancer.sessions import Exit, Session, Status


async def test_s_twice_starts_a_team_once(fake_home, tmp_path, monkeypatch):
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    team = teams.new_team("shop", str(tmp_path), "Goal", teams.parse_members("api: x"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.3)
        app.open_team(team, teams.start(team, {}))
        app.open_team(team, teams.start(team, {}))  # again, before the first ones show as open
        await pilot.pause(0.1)
    assert sorted(launch.title for launch in opened) == ["shop: api", "shop: lead"]


def test_a_background_rows_enter_attaches_to_it():
    from tabmancer.app import SessionPicker

    app = SessionPicker(days=14)
    app.background_live = {"bg-1": {"sessionId": "bg-1", "id": "7f3a", "kind": "background"}}
    session = Session("bg-1", None, cwd="C:/w/api", status=Status.BACKGROUND, exit=Exit.RUNNING,
                      last_active=datetime.now() - timedelta(minutes=1))
    made = app.launch_for(session)
    assert made.mode is Mode.ATTACH and made.argv == ["claude", "attach", "7f3a"]


async def test_hiding_a_row_leaves_the_cursor_where_it_was(tmp_path, monkeypatch):
    # The list is built again on each change, and its cursor went to the top: on the sixth row, x hid
    # it and the cursor landed on the newest session, so a second x hid that one, never picked.
    from conftest import _records

    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(app_module, "recent_shutdowns", list)
    monkeypatch.setattr(app_module, "open_at_shutdown", lambda sessions, shutdowns: set())
    project = tmp_path / "projects" / "C--work-demo"
    project.mkdir(parents=True)
    now = datetime.now().timestamp()
    for i in range(8):
        path = project / f"s{i}.jsonl"
        path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n"
                                for r in _records(f"do {i}", "done", f"Task {i}")), encoding="utf-8")
        os.utime(path, (now - i * 600, now - i * 600))
    app = SessionPicker(days=14)
    async with app.run_test(size=(140, 40)) as pilot:
        await wait_until(pilot, lambda: app.sessions)
        await pilot.press("down", "down", "down", "down", "down")
        row, first = app.table.cursor_row, app.current().session_id
        await pilot.press("x")
        await pilot.pause(0.2)
        assert app.table.cursor_row == row and app.current().session_id not in (first, "s0")
        second = app.current().session_id
        await pilot.press("x")
        await pilot.pause(0.2)
        assert sorted(app.marks.hidden) == sorted([first, second])


async def test_a_filter_starts_at_its_newest_match(tmp_path, monkeypatch):
    # Keeping the cursor's place when its row went (above) also kept it for a filter: on the seventh
    # row, /alpha landed on the third match, not the newest.
    from conftest import _records

    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(app_module, "recent_shutdowns", list)
    monkeypatch.setattr(app_module, "open_at_shutdown", lambda sessions, shutdowns: set())
    project = tmp_path / "projects" / "C--work-demo"
    project.mkdir(parents=True)
    now = datetime.now().timestamp()
    for i in range(8):
        word = "alpha" if i < 3 else "beta"
        path = project / f"s{i}.jsonl"
        path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n"
                                for r in _records(f"do {word} {i}", "done", f"{word} task {i}")), encoding="utf-8")
        os.utime(path, (now - i * 600, now - i * 600))
    app = SessionPicker(days=14)
    async with app.run_test(size=(140, 40)) as pilot:
        await wait_until(pilot, lambda: app.sessions)
        await pilot.press(*["down"] * 6)
        assert app.current().session_id.startswith("s") and "beta" in app.current().title
        await pilot.press("slash", *"alpha")
        await pilot.pause(0.3)
        assert app.current().session_id == "s0"


def test_the_dashboard_gives_the_footer_how_many_are_ticked():
    # Read from the code, as a guard against going back: hiding a project drops its ticks, and the terminal
    # dashboard gives footer.row how many are ticked (the core half is in test_scan_fixes).
    source = Path(__file__).resolve().parent.parent / "src" / "tabmancer" / "app.py"
    assert source.read_text(encoding="utf-8").count("len(self.selected), self.member_rows)") == 2
