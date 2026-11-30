"""The terminal dashboard's part of test_queued_elsewhere.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from tabmancer import engine


def test_the_terminals_rows_show_both_and_only_this_windows_own_go_with_it():
    from tabmancer.app import SessionPicker

    app = SessionPicker(days=14)
    app.queued_elsewhere = {"a": "self", "b": "self"}
    app.queued = {"b": "transcript"}
    assert app.shown_queued == {"a": "self", "b": "transcript"}
    assert app.engine.state.queued == {"b": "transcript"}  # q counts and saves only these
    assert isinstance(app.engine.state, engine.EngineState)
