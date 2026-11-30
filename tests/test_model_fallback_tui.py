"""The terminal dashboard's part of test_model_fallback.py: it needs the terminal extra (skipped without it)."""

import json

from conftest import wait_until
from test_model_fallback import notice, prompt, reply

from tabmancer import app as app_module
from tabmancer import sessions, teamview
from tabmancer.app import SessionPicker
from tabmancer.sessions import Exit


def open_session(tmp_path, **changes) -> sessions.Session:
    return sessions.Session(session_id="s", path=tmp_path / "s.jsonl", cwd="C:/work/demo", title="t",
                            exit=Exit.RUNNING, live_state="idle", **changes)


async def test_the_dashboard_says_once_that_the_model_fell_back(fake_home, monkeypatch):
    path = fake_home / "projects" / "C--work-demo" / "one.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(reply("claude-opus-5-5")) + "\n")
    monkeypatch.setattr(sessions, "_agents_json",
                        lambda include_finished=False: [{"sessionId": "one", "kind": "interactive", "status": "idle"}])
    monkeypatch.setattr(app_module, "LIVE_REFRESH_SECONDS", 0.1)
    monkeypatch.setattr(app_module, "FULL_POLL_EVERY", 1)
    app = SessionPicker(days=14, live=True)
    said = []
    async with app.run_test(size=(160, 40)) as pilot:
        real = app.notify
        monkeypatch.setattr(app, "notify", lambda text, **kw: said.append((text, kw)) or real(text, **kw))
        await wait_until(pilot, lambda: app.sessions.get("one") and app.sessions["one"].live_state)
        assert str(app.model_cell(app.sessions["one"])) == "opus 5.5"
        with path.open("a", encoding="utf-8") as f:
            for record in (prompt("next"), notice(), reply("claude-opus-4-8")):
                f.write(json.dumps(record) + "\n")
        await wait_until(pilot, lambda: app.sessions["one"].fell_back)
        await pilot.pause(0.5)  # more polls: it is said once
        told = [kw for text, kw in said if "Opus 5.5 → Opus 4.8 (safeguards)" in text]
        assert len(told) == 1 and told[0]["severity"] == "warning"
        cell = app.model_cell(app.sessions["one"])
        assert str(cell).startswith("opus 4.8↓")


def test_a_members_card_shows_the_model_that_answers(tmp_path):
    from tabmancer.picks import Pick

    assert teamview.card_model(None, Pick("sonnet", "high")) == ("sonnet/high", False)  # not open yet
    session = open_session(tmp_path, model="claude-sonnet-5-5")
    assert teamview.card_model(session, Pick("sonnet", "high")) == ("sonnet 5.5/high", False)
    session.model, session.fell_back = "claude-opus-4-8", "Opus 5.5 → Opus 4.8 (safeguards)"
    assert teamview.card_model(session, Pick("opus", "xhigh")) == ("opus 4.8↓/xhigh", True)
    session.exit = Exit.CLEAN  # closed: what it ran on, no alarm
    assert teamview.card_model(session, Pick("opus")) == ("opus 4.8", False)
