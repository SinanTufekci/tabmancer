"""`tabmancer --json`: every session as JSON, whatever is known of it."""

from __future__ import annotations

import json
from dataclasses import fields
from datetime import datetime
from pathlib import Path

from tabmancer import cli
from tabmancer.sessions import Session


def test_every_time_a_session_can_hold_goes_out_as_text(monkeypatch, capsys):
    at = datetime(2026, 12, 26, 21, 5)
    times = {field.name: at for field in fields(Session) if "datetime" in str(field.type)}
    assert {"since", "resets", "warm_until", "started", "last_active"} <= times.keys()
    waits = Session(session_id="s1", path=Path("s1.jsonl"), cwd="C:/demo/shop", **times)
    monkeypatch.setattr(cli, "find_sessions", lambda *_: [waits])
    monkeypatch.setattr(cli, "recent_shutdowns", list)
    cli.print_sessions(14, False, True)
    [row] = json.loads(capsys.readouterr().out)
    assert {row[name] for name in times} == {at.isoformat()}
    assert (row["session_id"], row["open_at_shutdown"]) == ("s1", False)
