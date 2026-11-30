"""The terminal dashboard's part of test_detailview.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import os

from conftest import wait_until

from tabmancer import demo
from tabmancer.app import TEAM_ROW
from tabmancer.sessions import Exit


async def test_a_teams_preview_says_as_many_open_as_the_list(tmp_path, monkeypatch):
    """On the demo the team reader's copies of the members are closed while the list has them open:
    the preview said '0 of 4 open' under a team row of open members."""
    for name in ("CLAUDE_CONFIG_DIR", "TABMANCER_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    app = demo.picker()
    for module, name, value in demo.stand_ins(tmp_path, live, app.told):
        monkeypatch.setattr(module, name, value)
    async with app.run_test(size=(200, 50)) as pilot:
        await wait_until(pilot, lambda: app.team_states
                         and all(f"{TEAM_ROW}{n}" in app.table.rows for n in app.team_states))
        assert app.team_states
        for split in (False, True):
            if app.split != split:
                app.action_toggle_split()
                await pilot.pause(0.1)
            for name in sorted(app.team_states):
                listed = app.team_members(name)
                app.table.move_cursor(row=app.table.get_row_index(f"{TEAM_ROW}{name}"))
                app.update_detail()
                running = sum(session.exit is Exit.RUNNING for _, session in listed)
                shown = app.detail.content.plain
                assert f"{running} of {len(app.team_states[name].team.members)} open" in shown, (split, name)
