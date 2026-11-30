"""The terminal dashboard's part of test_gitstate.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import io
import json

from conftest import wait_until
from rich.console import Console
from test_gitstate import git

from tabmancer.app import SessionPicker
from tabmancer.sessions import folder_key


def plain(renderable) -> str:
    console = Console(width=60, file=io.StringIO(), record=True)
    console.print(renderable)
    return console.export_text()


async def test_the_sidebar_and_the_preview_say_where_the_folder_stands(fake_home, tmp_path):
    work = tmp_path / "shop"
    work.mkdir()
    git(work, "init")
    (work / "app.py").write_text("print('hi')\n", encoding="utf-8")
    project = fake_home / "projects" / "C--shop"
    project.mkdir()
    records = [{"type": "user", "cwd": str(work), "entrypoint": "cli", "message": {"content": "start"}},
               {"type": "assistant", "cwd": str(work), "message": {"content": [{"type": "text", "text": "ok"}],
                                                                   "stop_reason": "end_turn"}}]
    (project / "s.jsonl").write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n",
                                     encoding="utf-8")
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.git)
        key = folder_key(str(work))
        assert app.git[key].changed == 1
        line = next(app.projects.get_option_at_index(i).prompt for i in range(app.projects.option_count)
                    if app.projects.get_option_at_index(i).id == key)
        assert "±" in plain(line) and "↑" not in plain(line)
        app.table.move_cursor(row=app.table.get_row_index("s"))
        await pilot.pause(0.1)
        assert "1 changed · no upstream" in plain(app.meta_table(app.sessions["s"]))
        app.show_git({}, failed={key})  # git did not answer this time: what was known stays
        assert app.git[key].changed == 1


def test_a_long_name_gives_way_to_the_marks_and_the_count():
    from rich.text import Text

    from tabmancer.widgets import project_line

    console = Console(width=20, file=io.StringIO(), record=True)
    console.print(project_line(("● ", ""), Text("a-very-long-project-name"), 12, "±↑"))
    line = console.export_text().rstrip("\n")
    assert line.endswith("±↑ 12") and "…" in line
