"""The terminal dashboard's part of test_rename.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import json

from conftest import box_has_focus
from conftest import wait_until as until

from tabmancer import app as app_module
from tabmancer import rename, sessions


async def test_r_renames_a_closed_session_and_hands_an_open_one_the_command(fake_home, monkeypatch):
    from tabmancer.app import NamePrompt, SessionPicker

    project = fake_home / "projects" / "C--work-demo"

    def fake_rename(session, name):  # what Claude itself writes
        with (project / f"{session.session_id}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": name}, separators=(",", ":")) + "\n")

    renamed, copied, notes = [], [], []
    monkeypatch.setattr(rename, "rename", lambda s, name: renamed.append(name) or fake_rename(s, name))
    monkeypatch.setattr(app_module, "copy_text", lambda app, text: copied.append(text))
    app = SessionPicker(days=14)
    monkeypatch.setattr(app, "notify", lambda message, **kw: notes.append(message))
    async with app.run_test(size=(150, 44)) as pilot:
        await until(pilot, lambda: "one" in app.sessions)
        app.table.move_cursor(row=app.table.get_row_index("one"))
        await pilot.press("r")
        assert isinstance(app.screen, NamePrompt)
        await box_has_focus(pilot, app)
        await pilot.press(*"Fresh name")  # the old name is selected: typing replaces it
        await pilot.press("enter")
        await until(pilot, lambda: app.sessions["one"].title == "Fresh name")
        assert renamed == ["Fresh name"] and "Fresh name" in str(app.table.get_cell("one", "title"))

        # Open: it has to rename itself, or its next turn writes the old name back.
        monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
            {"sessionId": "two", "kind": "interactive", "status": "idle"}])
        app.poll_live(full=True)
        await until(pilot, lambda: app.sessions["two"].live_state == "idle")
        app.table.move_cursor(row=app.table.get_row_index("two"))
        await pilot.press("r")
        await box_has_focus(pilot, app)
        await pilot.press(*"Other", "enter")
        await until(pilot, lambda: bool(copied))
        assert copied == ["/rename Other"] and renamed == ["Fresh name"]

        app.sessions["one"].cli = "codex"
        app.table.move_cursor(row=app.table.get_row_index("one"))
        await pilot.press("r")
        assert not isinstance(app.screen, NamePrompt) and "Only Claude Code" in notes[-1]
