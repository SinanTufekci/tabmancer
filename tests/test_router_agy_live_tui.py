"""The terminal dashboard's part of test_router_agy_live.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import sqlite3

import test_router_agy_live
from conftest import wait_until
from test_router_agy_live import SID, conversation, index

from tabmancer.sessions import Exit, Status

home = test_router_agy_live.home  # test_router_agy_live.py's fixture


async def test_the_dashboard_shows_an_agy_conversation_at_work_and_then_done(home):
    from tabmancer import clis, viewmodel
    from tabmancer.app import SessionPicker

    clis.set_enabled(["claude", "agy"])
    path = conversation(home, [3, 2])
    index(home, [SID])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: SID in app.sessions)
        assert viewmodel.state_id(app.sessions[SID]) == "working"
        con = sqlite3.connect(path)
        con.execute("INSERT INTO steps (idx, step_type, status) VALUES (2, 132, 9)")  # now held for your OK
        con.commit()
        con.close()
        app.poll_live(full=True)
        await wait_until(pilot, lambda: app.sessions[SID].live_state == "permission")
        assert viewmodel.state_id(app.sessions[SID]) == "needs-you"
        con = sqlite3.connect(path)
        con.execute("UPDATE steps SET status = 3")
        con.commit()
        con.close()
        app.poll_live(full=True)
        await wait_until(pilot, lambda: app.sessions[SID].exit is not Exit.RUNNING)
        assert app.sessions[SID].status is Status.DONE and app.sessions[SID].live_state == ""
