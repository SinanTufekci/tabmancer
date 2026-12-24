"""The terminal dashboard's part of test_limits.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from datetime import datetime, timedelta

from conftest import wait_until as wait_for
from test_limits import stopped_at, write

from tabmancer import app as app_module
from tabmancer import handover, sessions, typein
from tabmancer.app import LimitDialog, SessionPicker
from tabmancer.config import read_json
from tabmancer.launch import Mode, continue_prompt
from tabmancer.sessions import Status
from tabmancer.usage import Limit


async def test_a_limit_shows_when_it_lifts_and_is_not_counted_as_waiting_for_you(fake_home, monkeypatch):
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    write(fake_home, "open", stopped_at("You've hit your session limit · resets 11:59pm"))
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": "open", "kind": "interactive", "status": "idle"}])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: app.sessions.get("open") and app.sessions["open"].live_state)
        await pilot.pause(0.3)
        closed, opened = app.sessions["lim"], app.sessions["open"]
        assert str(app.status_cell(closed)).startswith("◐ limit · ") and "23:59" in str(app.status_cell(closed))
        assert str(app.status_cell(opened)).startswith("◐ limit · ")  # open, but waiting for the limit
        assert not app.cards["card-waiting"].has_class("alert")  # NEED YOU: nobody
        assert "1 at the limit" in str(app.cards["card-open"].beside.content)
        assert app.check_action("continue_at_reset", ()) is True  # c is in the footer now
        closed.resets = datetime.now() - timedelta(minutes=1)
        assert str(app.status_cell(closed)) == "◐ limit lifted"


async def choose(pilot, app, answer: str) -> list[str]:
    """c, then one of the dialog's ways: now, lift or off. Returns the ways it offered, in order."""
    from textual.widgets import OptionList

    await pilot.press("c")
    await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
    options = app.screen.query_one("#ways", OptionList)  # the ways; the sessions are a list above them
    ways = [options.get_option_at_index(i).id for i in range(options.option_count)]
    options.highlighted = ways.index(answer)
    await pilot.press("enter")
    await pilot.pause(0.1)
    return ways


async def test_c_says_what_going_on_costs_and_goes_on_with_the_ticked_or_hands_them_over(fake_home, monkeypatch):
    from textual.widgets import Label, OptionList, SelectionList

    write(fake_home, "big", stopped_at("You've hit your session limit · resets 11:59pm"))
    write(fake_home, "small", stopped_at("You've hit your session limit · resets 11:59pm"))
    opened, handed = [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    app = SessionPicker(days=14)
    monkeypatch.setattr(app, "open_handover", lambda session, how=None: handed.append((session.session_id, how)))
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: {"big", "small"} <= set(app.sessions))
        app.sessions["big"].context, app.sessions["small"].context = 612_000, 40_000
        await pilot.press("c")
        await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
        dialog = app.screen
        which = dialog.query_one("#which", SelectionList)
        lines = {which.get_option_at_index(i).value: str(which.get_option_at_index(i).prompt) for i in range(2)}
        assert "612k context" in lines["big"] and "40k context" in lines["small"]
        assert "652k tokens" in str(dialog.query_one(".cost", Label).render())  # both ticked to begin with
        which.deselect("big")
        await pilot.pause(0.1)
        assert "40k tokens" in str(dialog.query_one(".cost", Label).render())
        ways = dialog.query_one("#ways", OptionList)
        ways.highlighted = [ways.get_option_at_index(i).id for i in range(ways.option_count)].index("now")
        await pilot.press("enter")
        await wait_for(pilot, lambda: opened)
        assert [launch.session_id for launch in opened] == ["small"]  # the big one waits
        await pilot.press("c")
        await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
        ways = app.screen.query_one("#ways", OptionList)
        ways.highlighted = [ways.get_option_at_index(i).id for i in range(ways.option_count)].index("handover")
        await pilot.press("enter")
        await wait_for(pilot, lambda: handed)
        assert sorted(handed) == [("big", "transcript"), ("small", "transcript")]  # written from the transcript


async def test_signed_in_again_a_session_waiting_for_its_limit_goes_on_now(fake_home, monkeypatch):
    write(fake_home, "open", stopped_at("You've hit your session limit · resets 11:59pm"))
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": "open", "kind": "interactive", "status": "idle"}])
    typed = []
    monkeypatch.setattr(typein, "type_into", lambda session_id, text, **_: typed.append((session_id, text)) or True)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: app.sessions.get("open") and app.sessions["open"].live_state)
        await choose(pilot, app, "lift")
        app.continue_due()
        assert not typed and app.armed  # waiting for 23:59
        app.sessions["open"].signed_in_again = True  # /login in it, another account
        app.continue_due()
        await wait_for(pilot, lambda: typed)
        assert typed == [("open", continue_prompt(Status.LIMIT))] and not app.armed


async def test_c_continues_them_when_the_limit_lifts(fake_home, monkeypatch):
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    write(fake_home, "open", stopped_at("You've hit your session limit · resets 11:59pm"))
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": "open", "kind": "interactive", "status": "idle"}])
    opened, closed_tabs, typed = [], [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(handover, "close", lambda session, open_ones, again="": closed_tabs.append(session.session_id))
    monkeypatch.setattr(typein, "type_into", lambda session_id, text, **_: typed.append((session_id, text)) or True)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: app.sessions.get("open") and app.sessions["open"].live_state)
        assert await choose(pilot, app, "lift") == ["lift", "now", "handover"]  # no reading of the plan: waiting first
        assert set(app.armed) == {"lim", "open"}
        cell = str(app.mode_cell(app.sessions["lim"]))
        assert cell.startswith("▶ at ") and cell.endswith("23:59")
        assert set(read_json("config.json")["continue_at_reset"]) == {"lim", "open"}  # kept over a restart
        assert await choose(pilot, app, "off") == ["lift", "now", "handover", "off"]
        assert not app.armed and read_json("config.json")["continue_at_reset"] == {}
        await choose(pilot, app, "lift")
        app.continue_due()  # not yet: nothing opens
        assert not opened and app.armed
        app.armed = dict.fromkeys(app.armed, datetime.now() - timedelta(minutes=2))  # the limit has lifted
        app.continue_due()
        await wait_for(pilot, lambda: opened and typed)
        assert typed == [("open", continue_prompt(Status.LIMIT))] and not closed_tabs  # in its own tab
        assert [launch.session_id for launch in opened] == ["lim"]
        assert opened[0].mode is Mode.AUTO and opened[0].argv[-1] == continue_prompt(Status.LIMIT)
        assert not app.armed


async def test_a_session_gone_on_by_hand_is_left_alone(fake_home, monkeypatch):
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: "lim" in app.sessions)
        await choose(pilot, app, "lift")
        app.sessions["lim"].status = Status.DONE  # continued by hand meanwhile
        app.sessions["lim"].resets = None
        app.armed["lim"] = datetime.now() - timedelta(minutes=2)
        app.continue_due()
        assert not opened and not app.armed
        assert app.check_action("continue_at_reset", ()) is False  # nothing to continue: not in the footer


async def test_c_continues_them_now_after_signing_in_with_another_account(fake_home, monkeypatch):
    # The limit stands until 23:59 on the account that hit it; signed in with another, the plan has room.
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    write(fake_home, "open", stopped_at("You've hit your session limit · resets 11:59pm"))
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": "open", "kind": "interactive", "status": "idle"}])
    opened, closed_tabs, typed = [], [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(handover, "close", lambda session, open_ones, again="": closed_tabs.append(session.session_id))
    monkeypatch.setattr(typein, "type_into", lambda session_id, text, **_: typed.append((session_id, text)) or True)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: app.sessions.get("open") and app.sessions["open"].live_state)
        app.limits = [Limit("session", 12, None, ""), Limit("week", 40, None, "")]
        assert await choose(pilot, app, "now") == ["now", "lift", "handover"]  # room on the plan: now comes first
        await wait_for(pilot, lambda: opened and typed)
        # The open one goes on in its own tab: a prompt is all it needs to carry on, on the new account.
        assert typed == [("open", continue_prompt(Status.LIMIT))] and not closed_tabs
        assert [launch.session_id for launch in opened] == ["lim"]
        assert not app.armed


async def test_an_open_one_that_cannot_be_typed_into_is_left_as_it_is(fake_home, monkeypatch):
    write(fake_home, "open", stopped_at("You've hit your session limit · resets 11:59pm"))
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": "open", "kind": "interactive", "status": "idle"}])
    opened, closed_tabs, told = [], [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(handover, "close", lambda session, open_ones, again="": closed_tabs.append(session.session_id))
    monkeypatch.setattr(typein, "type_into", lambda session_id, text, **_: False)  # e.g. not on Windows
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: app.sessions.get("open") and app.sessions["open"].live_state)
        monkeypatch.setattr(app, "notify", lambda message, **how: told.append(message))
        await choose(pilot, app, "now")
        await wait_for(pilot, lambda: told)
        assert not closed_tabs and not opened  # its tab is never closed, nor a second one opened
        assert told == ["Could not write in the tab of demo: type “continue” there yourself."]


async def test_the_limit_dialog_says_how_full_the_plan_is(fake_home, monkeypatch):
    from textual.widgets import Label

    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_for(pilot, lambda: "lim" in app.sessions)
        app.limits = [Limit("session", 100, None, ""), Limit("week", 60, None, "")]
        await pilot.press("c")
        await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
        assert "Your plan now: session 100% · week 60%" in str(app.screen.query_one(".plan", Label).render())
        await pilot.press("escape")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, LimitDialog) and not app.armed  # Esc: nothing changes
