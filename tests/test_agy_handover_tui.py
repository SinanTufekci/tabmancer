"""The terminal dashboard's part of test_agy_handover.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import pytest
from test_agy_picker import HYDROGEN

from tabmancer.sessions import Session


@pytest.mark.parametrize(("cli", "on_path", "offered"), [
    ("agy", True, ["self", "transcript"]), ("agy", False, ["transcript"]), ("codex", True, ["transcript"])])
async def test_h_offers_an_agy_session_to_write_its_own(fake_home, monkeypatch, cli, on_path, offered):
    from textual.widgets import OptionList

    from tabmancer import clis
    from tabmancer.app import SessionPicker
    from tabmancer.handoverview import HandoverDialog

    monkeypatch.setattr(clis, "installed", lambda name: f"/bin/{name}" if on_path else None)
    session = Session(session_id="g", path=None, cwd=str(fake_home), cli=cli, model=HYDROGEN)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await app.push_screen(HandoverDialog(session))
        await pilot.pause(0.1)
        options = app.screen.query_one(OptionList)
        assert [options.get_option_at_index(i).id for i in range(options.option_count)] == offered
        if offered[0] == "self":
            assert "on the chain's model (Antigravity)" in str(options.get_option_at_index(0).prompt)
