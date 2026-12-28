"""The terminal dashboard's part of test_handover.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import wait_until as until
from test_handover import reply, stamp, write

from tabmancer import app as app_module
from tabmancer import focus, handover, sessions, summarize, teams
from tabmancer.launch import Mode
from tabmancer.sessions import Exit


async def test_the_dashboard_warns_once_and_hands_over_both_ways(fake_home, monkeypatch):
    from tabmancer.app import SessionPicker
    from tabmancer.handoverview import HandoverDialog

    opened, done = [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(app_module, "LIVE_REFRESH_SECONDS", 0.1)
    monkeypatch.setattr(app_module, "FULL_POLL_EVERY", 1)
    project = fake_home / "projects" / "C--work-demo"
    write(project / "big.jsonl", [{"type": "user", "cwd": "C:/work/demo", "entrypoint": "cli",
                                   "timestamp": stamp(7200), "message": {"content": "a long job"}},
                                  reply("working on it", 800_000)])
    live = {"big": "busy"}  # the open session and its state; closing its tab ends it
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": sid, "kind": "interactive", "status": state} for sid, state in live.items()])

    def close_tab(title):
        done.append(("close", title))
        live.clear()
        return True

    monkeypatch.setattr(focus, "close_tab", close_tab)
    monkeypatch.setattr(handover, "_registry_sessions", list)
    monkeypatch.setattr(handover, "write_itself",
                        lambda s: done.append(("write", s.session_id)) or f"## Goal\nFinish {s.session_id}.")
    app = SessionPicker(days=14)
    notes = []
    monkeypatch.setattr(app, "notify", lambda message, **kw: notes.append(message))
    async with app.run_test(size=(150, 44)) as pilot:
        await until(pilot, lambda: "big" in app.told_crowded)
        await pilot.pause(0.5)
        crowded = [n for n in notes if "its context is 800k" in n]
        assert len(crowded) == 1 and "has been going for" in crowded[0]  # once, however many polls
        assert "/compact" in crowded[0]  # the other way to go on: the same session, shrunk
        assert str(app.table.get_cell("big", "exit")) == "▰▰▰▱ 80%"

        # A session at work: the dialog says it waits for it to finish; Esc leaves it be.
        app.table.move_cursor(row=app.table.get_row_index("big"))
        await pilot.pause(0.1)
        facts = [strip.text for strip in app.meta.render_lines(app.meta.region.reset_offset)]
        hint = [line for line in facts if "/compact" in line]
        assert len(hint) == 1 and "h: new phase" in hint[0]  # both ways on, in one line
        await pilot.press("h")
        what = str(app.screen.query_one("#handover-what").render())
        assert "as soon as it finishes" in what and "/compact" in what
        await pilot.press("escape")
        assert not isinstance(app.screen, HandoverDialog) and not app.queued

        # A closed session writes its own, resumed in the background; there is nothing to close.
        app.table.move_cursor(row=app.table.get_row_index("one"))
        await pilot.press("h")
        assert isinstance(app.screen, HandoverDialog)
        await pilot.press("enter")  # the first choice: let the session write it
        await until(pilot, lambda: len(opened) == 1)
        assert done == [("write", "one")]
        assert opened[0].mode is Mode.NEW and opened[0].prompt.endswith("## Goal\nFinish one.")

        # From the transcript: one claude -p call, then the fresh session.
        monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180: "## Goal\nFinish two.")
        app.table.move_cursor(row=app.table.get_row_index("two"))
        await pilot.press("h", "down", "enter")
        await until(pilot, lambda: len(opened) == 2)
        assert opened[1].prompt.endswith("## Goal\nFinish two.") and opened[1].cwd == "C:/work/demo"

        # An open session that waits for you: its tab closes, then it writes, then the fresh one opens.
        live["big"] = "idle"
        await until(pilot, lambda: app.sessions["big"].live_state == "idle")
        app.table.move_cursor(row=app.table.get_row_index("big"))
        await pilot.press("h")
        assert "closed first" in str(app.screen.query_one("#handover-what").render())
        await pilot.press("enter")
        await until(pilot, lambda: len(opened) == 3)
        assert done[-2:] == [("close", app.sessions["big"].title), ("write", "big")]
        assert opened[2].prompt.endswith("## Goal\nFinish big.")

        # Its tab cannot be found: it writes nothing and stays open. From the transcript, the
        # fresh session still opens, and you are told the old one is open.
        live["big"] = "idle"
        await until(pilot, lambda: app.sessions["big"].exit is Exit.RUNNING)
        monkeypatch.setattr(focus, "close_tab", lambda title: False)
        app.table.move_cursor(row=app.table.get_row_index("big"))
        await pilot.press("h", "enter")
        await until(pilot, lambda: "not found" in notes[-1])
        assert "was not handed over" in notes[-1] and len(done) == 3 and len(opened) == 3
        app.table.move_cursor(row=app.table.get_row_index("big"))
        await pilot.press("h", "down", "enter")
        await until(pilot, lambda: len(opened) == 4)
        await until(pilot, lambda: "still open" in notes[-1])

        # A team member's fresh session takes its name: with the old one left open, a message to
        # the member had two sessions to go to. So nothing opens, and you are told.
        class Teams:  # teams as the dashboard sees it, with big a member of one
            def __getattr__(self, name):
                return getattr(teams, name)

            def member_of(self, session, saved=None):
                return ("shop", "api") if session.session_id == "big" else None

        monkeypatch.setattr(app_module, "teams", Teams())
        app.table.move_cursor(row=app.table.get_row_index("big"))
        await pilot.press("h", "down", "enter")
        await until(pilot, lambda: "was not handed over" in notes[-1])
        assert len(opened) == 4


async def test_h_on_a_busy_session_hands_it_over_once_it_finishes(fake_home, monkeypatch):
    from tabmancer.app import SessionPicker
    from tabmancer.handoverview import HandoverDialog

    opened, done = [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(app_module, "LIVE_REFRESH_SECONDS", 0.1)
    monkeypatch.setattr(app_module, "FULL_POLL_EVERY", 1)
    project = fake_home / "projects" / "C--work-demo"
    write(project / "big.jsonl", [{"type": "user", "cwd": "C:/work/demo", "entrypoint": "cli",
                                   "timestamp": stamp(300), "message": {"content": "a long job"}},
                                  reply("working on it", 800_000)])
    live = {"big": "busy"}
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": sid, "kind": "interactive", "status": state} for sid, state in live.items()])

    def close_tab(title):
        done.append(("close", title))
        live.clear()
        return True

    monkeypatch.setattr(focus, "close_tab", close_tab)
    monkeypatch.setattr(handover, "_registry_sessions", list)
    monkeypatch.setattr(handover, "write_itself",
                        lambda s: done.append(("write", s.session_id)) or f"## Goal\nFinish {s.session_id}.")
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await until(pilot, lambda: app.sessions.get("big") and app.sessions["big"].live_state == "busy")
        app.table.move_cursor(row=app.table.get_row_index("big"))
        await pilot.press("h", "enter")  # let the session write it: queued, nothing closed yet
        assert app.queued == {"big": "self"} and not done
        assert str(app.mode_cell(app.sessions["big"])) == "▶ hand over"
        await pilot.press("h")  # again: not after all
        assert not app.queued and not isinstance(app.screen, HandoverDialog)
        await pilot.press("h", "enter")
        await pilot.pause(0.5)
        assert not done and not opened  # still working: it waits
        live["big"] = "idle"  # it finished
        await until(pilot, lambda: len(opened) == 1)
        assert done == [("close", app.sessions["big"].title), ("write", "big")]
        assert opened[0].prompt.endswith("## Goal\nFinish big.") and not app.queued
