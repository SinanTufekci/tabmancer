"""The terminal dashboard's part of test_tokens.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import io
import json
import time

import test_tokens
from test_tokens import reply

home = test_tokens.home  # test_tokens.py's fixture


async def until(pilot, check, said="the condition never became true"):
    """By the clock (20 s at most), not a count of pauses: a loaded machine may take longer."""
    end = time.monotonic() + 20
    while time.monotonic() < end:
        await pilot.pause(0.05)
        if check():
            return
    raise AssertionError(said)


async def counted(pilot, app):
    await until(pilot, lambda: app.sessions and app.token_report is not None, "tokens were never counted")


def add_reply(home, folder, name, records):
    path = home / "projects" / folder / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records))


async def test_the_dashboard_shows_where_tokens_went(fake_home):
    from rich.console import Console

    from tabmancer.app import SessionPicker
    from tabmancer.statsview import StatsScreen as TokensScreen
    from tabmancer.statsview import render
    from tabmancer.widgets import folder_key

    add_reply(fake_home, "C--work-demo", "one", [reply("msg_a", output=2_000_000, read=0)])
    other = dict(reply("msg_b", output=500_000, read=0), cwd="C:/work/other")
    add_reply(fake_home, "C--work-other", "three", [{**other, "type": "user", "entrypoint": "cli",
                                                      "message": {"content": "go"}}, other])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await counted(pilot, app)
        assert app.cards["card-tokens"].caption_text == "million · 2.5M output"
        one = app.sessions["one"]
        labels = [str(cell) for cell in app.meta_table(one).columns[0]._cells]
        assert "Tokens" in labels
        assert app.activity_target[-1] == 2_500_000 + 2 * 52  # both projects, today (output + 2 fresh + 50 written)
        app.project_filter = folder_key("C:/work/demo")
        app.update_chart()
        assert app.activity_target[-1] == 2_000_052
        await pilot.press("u")
        await until(pilot, lambda: isinstance(app.screen, TokensScreen))
        console = Console(record=True, width=120, file=io.StringIO())
        console.print(render(app.token_report, app.sessions, "#d97757"))
        shown = console.export_text()
        assert "TOP SESSIONS" in shown and "First task" in shown and "other" in shown
        assert "claude-opus-5-5" in shown
        await pilot.press("escape")
        await until(pilot, lambda: not isinstance(app.screen, TokensScreen), "the stats screen stayed open")
