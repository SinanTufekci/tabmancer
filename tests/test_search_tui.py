"""The terminal dashboard's part of test_search.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import io

from conftest import wait_until as wait_for
from rich.console import Console
from test_search import line, prompt, reply

from tabmancer.app import SessionPicker


async def test_the_filter_finds_words_said_anywhere_and_shows_where(fake_home):
    project = fake_home / "projects" / "C--work-demo"
    (project / "deep.jsonl").write_text(line(prompt("look at the auth flow")) + line(reply("Hmm."))
                                        + line(prompt("and then?"))
                                        + line(reply("The cookie path was wrong, so the session looped."))
                                        + line(prompt("ok thanks")) + line(reply("Anytime.")), encoding="utf-8")
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: "deep" in app.search.entries)
        await pilot.press("slash", *"cookie path")
        await wait_for(pilot, lambda: [s.session_id for s in app.visible()] == ["deep"])
        app.table.move_cursor(row=0)
        await pilot.pause(0.1)
        console = Console(width=120, file=io.StringIO(), record=True)
        console.print(app.detail.content)
        found = next(row for row in console.export_text().split("\n") if row.startswith("Found"))
        assert "cookie path was wrong" in found
