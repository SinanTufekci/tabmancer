"""The terminal dashboard's part of test_clis.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import test_clis
from conftest import wait_until
from test_clis import event, meta, rollout

from tabmancer import clis
from tabmancer.launch import Mode

codex_home = test_clis.codex_home  # test_clis.py's fixture


async def test_the_dashboard_lists_and_opens_codex_sessions(fake_home, codex_home, monkeypatch):
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker
    from tabmancer.clisettings import CliSettings

    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    rollout(codex_home, [meta(cwd="C:/work/demo"), event("user_message", message="codex task"),
                         event("task_complete")])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.sessions)
        assert "c1" not in app.sessions  # Codex is off
        await pilot.press("comma")
        assert isinstance(app.screen, CliSettings)
        await pilot.press("down", "space", "enter")  # turn Codex on
        await wait_until(pilot, lambda: "c1" in app.sessions)
        assert clis.enabled() == ["claude", "codex"]
        assert str(app.table.get_cell("c1", "exit")) == "codex"
        app.table.move_cursor(row=app.table.get_row_index("c1"))
        await pilot.press("m", "m")  # resume -> auto -> fork: Codex can fork
        assert app.mode(app.sessions["c1"]) is Mode.FORK
        await pilot.press("m", "enter")
        assert opened and opened[-1].argv == ["codex"] and opened[-1].cwd == "C:/work/demo"
