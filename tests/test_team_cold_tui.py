"""The terminal dashboard's part of test_team_cold.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from test_team_cold import team

from tabmancer.app import SessionPicker
from tabmancer.sessions import Exit, Session
from tabmancer.teamview import cold_note


def closed(context: int, hours: float) -> Session:
    return Session(session_id=f"s{context}{hours}", path=Path("x.jsonl"), context=context, exit=Exit.CLEAN,
                   last_active=datetime.now() - timedelta(hours=hours))


def test_the_note_counts_members_whose_cache_has_gone():
    shop = team()
    sessions = {"lead": closed(300_000, 14), "api": closed(220_000, 14), "ui": closed(40_000, 14)}
    note = cold_note(shop, sessions)
    assert note is not None and "520k of conversation again (2 sessions)" in note  # ui is too small to count
    assert "h twice hands it over" in note and "220k less" in note
    assert cold_note(shop, {"lead": closed(300_000, 14), "api": closed(220_000, 0.5)}) is None  # api still cached
    assert cold_note(shop, {"lead": closed(300_000, 14)}) is None  # the lead alone: a handover writes it again too
    running = closed(220_000, 14)
    running.exit = Exit.RUNNING
    assert cold_note(shop, {"api": running}) is None  # open: not started again


async def test_a_cold_team_starts_on_the_second_press(fake_home):
    shop = team()
    sessions = {"lead": closed(300_000, 14), "api": closed(220_000, 14)}
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await pilot.pause(0.1)
        assert not app.cold_start_ok(shop, sessions)  # first: what it costs
        assert app.cold_start_ok(shop, sessions)  # again: it starts
        assert not app.cold_start_ok(shop, sessions)  # a later start says it again
        warm = {"lead": closed(300_000, 0.2), "api": closed(220_000, 0.2)}
        assert app.cold_start_ok(shop, warm)  # cache still there: at once
