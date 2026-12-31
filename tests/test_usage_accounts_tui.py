"""The terminal dashboard's part of test_usage_accounts.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from datetime import datetime, timedelta

from conftest import workers_done
from test_accounts import MINE, MINE_NAME, claude_in
from test_limits import stopped_at, write
from test_limits_tui import wait_for
from test_usage_accounts import PERSONAL, TEAM, lines

from tabmancer import accounts, usage
from tabmancer.usage import Limit


async def test_a_reading_taken_across_a_switch_is_dropped_and_read_again(fake_home, monkeypatch):
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    claude_in(fake_home)  # the Team seat
    reads = []

    def read_all():
        reads.append(accounts.claude().key)
        if len(reads) == 1:  # signed in to the personal plan while claude -p /usage ran
            claude_in(fake_home, org=MINE, kind="claude_max", name=MINE_NAME)
        return [Limit("session", 100 if len(reads) == 1 else 15, None, "")]

    monkeypatch.setattr(usage, "read_all", read_all)
    monkeypatch.setattr(app_module, "ACCOUNTS_SECONDS", 3600)  # its next look is the test's, however slow the reading is
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: reads)
        await workers_done(pilot, app, "usage")
        assert lines() == []  # whose limits those were is not known: none kept, none shown
        app.show_accounts()  # its next look (every few seconds) sees the switch: read again
        await wait_for(pilot, lambda: len(reads) >= 2 and lines())
        await workers_done(pilot, app, "usage")
        assert [lim.percent for lim in app.limits] == [15]
    assert reads[0] == TEAM.key
    assert [(line["account"], line["limits"][0]["percent"]) for line in lines()] == [(PERSONAL.key, 15)]


async def test_c_and_a_say_how_the_other_account_stood(fake_home, monkeypatch):
    from textual.widgets import Label, OptionList

    from tabmancer.accountsview import AccountsDialog
    from tabmancer.app import LimitDialog, SessionPicker

    claude_in(fake_home)
    accounts.remember(PERSONAL, "2026-11-23T09:00:00")
    now = datetime.now()
    usage.record([Limit("session", 12, now + timedelta(hours=3), ""), Limit("week", 40, now + timedelta(days=2), "")],
                 now=now - timedelta(minutes=45), account=PERSONAL.key)
    monkeypatch.setattr(usage, "read_all", lambda: [Limit("session", 100, None, ""), Limit("week", 60, None, "")])
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 44)) as pilot:
        await wait_for(pilot, lambda: "lim" in app.sessions and app.limits)
        await pilot.press("c")
        await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
        plan = str(app.screen.query_one(".plan", Label).render())
        assert "Your plan now: session 100% · week 60%" in plan
        assert "s@example.com · personal · Max 5x: session 12% · week 40%, resets " in plan and " · read 45m ago" in plan
        await pilot.press("escape")
        await pilot.pause(0.1)
        await pilot.press("A")
        await wait_for(pilot, lambda: isinstance(app.screen, AccountsDialog))
        options = app.screen.query_one(OptionList)
        said = {options.get_option_at_index(i).id: str(options.get_option_at_index(i).prompt)
                for i in range(options.option_count)}
        assert "session 12% · week 40%, resets " in said[PERSONAL.key] and " · read 45m ago" in said[PERSONAL.key]
        assert "read" not in said[TEAM.key]  # signed in now: its limits are in the top bar


async def test_bit_and_the_desktop_note_say_the_other_account_has_room(fake_home, monkeypatch):
    from tabmancer import toast
    from tabmancer.app import SessionPicker
    from tabmancer.viewmodel import lifts

    claude_in(fake_home)  # the Team seat, at its limit
    accounts.remember(PERSONAL, "2026-11-23T09:00:00")
    now = datetime.now()
    usage.record([Limit("session", 12, now + timedelta(hours=3), "")], now=now - timedelta(minutes=45),
                 account=PERSONAL.key)
    monkeypatch.setattr(usage, "read_all", list)
    resets = (now + timedelta(hours=2)).strftime("%I:%M%p").lstrip("0").lower()
    write(fake_home, "lim", stopped_at(f"You've hit your session limit · resets {resets}"))
    sent = []
    monkeypatch.setattr(toast, "enabled", lambda: True)
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 44)) as pilot:
        await wait_for(pilot, lambda: "lim" in app.sessions and app.told_limit)
        said = " ".join(saying.text for saying in app.mascot.bubbles)
        assert "s@example.com · personal has room (session 12%, 45m ago): A to switch" in said
        app.send_toast = lambda _title, body: sent.append(body)  # the dashboard's own, set on it alone
        app.app_focus = False  # not in front (asked outside Windows only)
        app.tell_desktop([app.sessions["lim"]])
        opens = lifts(app.sessions["lim"].resets)
    (body,) = sent
    assert body.splitlines()[1] == (f"s@example.com · Example Labs: limit reached (opens {opens}) · "
                                    "s@example.com · personal has room (session 12%, 45m ago): A to switch")
