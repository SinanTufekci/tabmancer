"""The terminal dashboard's part of test_keep_warm.py: it needs the terminal extra (skipped without it)."""

import json

from conftest import wait_until
from test_keep_warm import background, prompt, reply, started

from tabmancer import sessions


async def test_the_dashboard_rings_when_its_turn_ends_with_a_sleep_running(fake_home, monkeypatch):
    """The seam: the poll reads the transcript, mark_live tells the sleep apart, and the dashboard
    sees a session that was working now waiting for you (the bell, j), as with an idle one."""
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    path = fake_home / "projects" / "C--work-demo" / "one.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(prompt("fix the bug", 0.2)) + "\n")  # at work: its new message has no reply yet
    state = {"value": [{"sessionId": "one", "kind": "interactive", "status": "busy"}]}
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: state["value"])
    monkeypatch.setattr(app_module, "LIVE_REFRESH_SECONDS", 0.1)
    monkeypatch.setattr(app_module, "FULL_POLL_EVERY", 1)
    app = SessionPicker(days=14, live=True)
    bells = []
    monkeypatch.setattr(app, "bell", lambda: bells.append(1))
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: app.sessions.get("one") and app.sessions["one"].live_state == "busy")
        assert app.sessions["one"].live_state == "busy"
        with path.open("a", encoding="utf-8") as f:  # it ends its turn and keeps its cache warm
            for record in (background("t1", "sleep 3300", 0.1), started("t1", 0.1), reply(minutes_ago=0)):
                f.write(json.dumps(record) + "\n")
        await wait_until(pilot, lambda: app.sessions["one"].live_state == "idle")
        assert app.sessions["one"].live_state == "idle"  # Claude Code still says busy
        assert bells == [1]
