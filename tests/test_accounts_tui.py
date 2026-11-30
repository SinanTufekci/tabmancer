"""The terminal dashboard's part of test_accounts.py: it needs the terminal extra (skipped without it)."""

import contextlib
import os

import pytest
from conftest import wait_until
from test_accounts import ME, MINE, MINE_NAME, TEAM_A, claude_in, claude_signed_in
from textual.widgets import Static

from tabmancer import accounts, config
from tabmancer.accounts import Account
from tabmancer.app import SessionPicker
from tabmancer.config import config_dir


async def test_the_top_bar_shows_the_accounts_beside_the_plan_limits(fake_home, monkeypatch):
    claude_signed_in(fake_home, "you@example.com", "claude_max", "default_claude_max_5x")
    app = SessionPicker(days=14)
    async with app.run_test(size=(200, 40)) as pilot:
        await pilot.pause(0.3)
        account = app.topbar.query_one("#account", Static)
        assert str(account.render()) == "you@example.com · Max 5x"
        parts = [child.id for child in app.topbar.children]
        assert parts.index("account") == parts.index("usage") - 1  # right beside the limits
        claude_signed_in(fake_home, "other@example.com", "claude_pro", "")  # /login elsewhere
        os.utime(fake_home / ".claude.json", (1, 2))  # a different time, however fast the test
        app.show_accounts()  # as the dashboard does every few seconds
        await pilot.pause(0.1)
        assert str(account.render()) == "other@example.com · Pro"
        await pilot.resize_terminal(60, 40)  # little room left: it gives way first
        await pilot.pause(0.2)
        assert "Pro" not in str(account.render())


async def test_signed_in_with_another_account_the_sessions_a_limit_stopped_can_go_on(fake_home, monkeypatch):
    from test_limits import stopped_at, write

    from tabmancer import viewmodel

    claude_signed_in(fake_home, "a@example.com")
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: "lim" in app.sessions and accounts.limited_on())
        assert app.signed_as == "a@example.com" and accounts.limited_on() == {"lim": "a@example.com"}
        assert not app.sessions["lim"].signed_in_again  # stopped on the account signed in now: it waits
        claude_signed_in(fake_home, "b@example.com")  # A, or claude auth login, or /login anywhere
        os.utime(fake_home / ".claude.json", (1, 2))
        app.show_accounts()
        await pilot.pause(0.1)
        assert app.sessions["lim"].signed_in_again and accounts.limited_on() == {"lim": "a@example.com"}
        assert viewmodel.limit_words(app.sessions["lim"])[0] == "◐ signed in again"
        assert any("can go on" in saying.text for saying in app.mascot.bubbles)


async def test_a_signs_in_with_another_account_through_claude_codes_own_sign_in(fake_home, monkeypatch):
    from textual.widgets import OptionList

    from tabmancer import app as app_module
    from tabmancer.accountsview import AccountsDialog

    claude_signed_in(fake_home, "a@example.com")
    accounts.remember(Account("claude", "b@example.com", "Team"), "2026-11-01T10:00:00")
    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("A")
        await wait_until(pilot, lambda: isinstance(app.screen, AccountsDialog))
        options = app.screen.query_one(OptionList)
        ids = [options.get_option_at_index(i).id for i in range(options.option_count)]
        assert ids == ["a@example.com", "b@example.com", "+"] and options.get_option_at_index(0).disabled
        assert options.highlighted == 1  # the first one to switch to
        await pilot.press("enter")
        await wait_until(pilot, lambda: opened)
        assert opened[0].argv == ["claude", "auth", "login", "--email", "b@example.com"]  # its own sign-in
        assert opened[0].env == ()  # no browsers found (as in every test): the page opens as it always did


async def test_a_opens_each_accounts_sign_in_page_where_you_picked_for_it(fake_home, monkeypatch):
    from textual.widgets import OptionList

    from tabmancer import app as app_module
    from tabmancer import browsers
    from tabmancer.accountsview import AccountsDialog
    from tabmancer.browsers import Place

    claude_signed_in(fake_home, "a@example.com")
    accounts.remember(Account("claude", "c@example.com", "Max 5x"), "2026-11-01T09:00:00")
    accounts.remember(Account("claude", "b@example.com", "Team"), "2026-11-01T10:00:00")
    places = [Place(browsers.DEFAULT, "default browser"),
              Place("chrome:Default", "Chrome · Personal", ("chrome", "--profile-directory=Default"), "C@example.com"),
              Place("chrome:Profile 3", "Chrome · Work", ("chrome", "--profile-directory=Profile 3")),
              Place("chrome:private", "Chrome · private window", ("chrome", "--incognito"))]
    monkeypatch.setattr(browsers, "places", lambda: list(places))
    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])

    async def open_dialog(pilot):
        await pilot.press("A")
        await wait_until(pilot, lambda: isinstance(app.screen, AccountsDialog))
        options = app.screen.query_one(OptionList)
        return options, {options.get_option_at_index(i).id: str(options.get_option_at_index(i).prompt)
                         for i in range(options.option_count)}

    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.3)
        options, said = await open_dialog(pilot)
        assert "opens in" not in said["a@example.com"]  # signed in now: nothing to open
        assert said["b@example.com"].endswith("opens in default browser")  # no profile says it is b's
        assert said["c@example.com"].endswith("opens in Chrome · Personal")  # its Google account: a guess
        assert said["+"].endswith("opens in default browser")
        assert "←/→  where it opens" in str(app.screen.query(".hint").first().render())
        assert options.highlighted == 1  # b
        await pilot.press("right", "right")  # Chrome · Personal, then Chrome · Work
        await pilot.pause(0.1)
        assert str(options.get_option_at_index(1).prompt).endswith("opens in Chrome · Work")
        assert accounts.opens_in() == {"b@example.com": "chrome:Profile 3"}  # kept at once, Esc or not
        await pilot.press("enter")
        await wait_until(pilot, lambda: opened)
        login = opened[0]
        assert login.argv == ["claude", "auth", "login", "--email", "b@example.com"]  # still its own sign-in
        env = dict(login.env)
        assert env["TABMANCER_OPEN_IN"] == "chrome:Profile 3" and env["BROWSER"].endswith(("open-in.cmd", "open-in.sh"))
        await pilot.pause(0.1)
        _, said = await open_dialog(pilot)  # the next time: as picked
        assert said["b@example.com"].endswith("opens in Chrome · Work")
        await pilot.press("left", "left")
        await pilot.pause(0.1)
        await pilot.press("enter")
        await wait_until(pilot, lambda: len(opened) == 2)
        assert opened[1].env == ()  # back to the browser as links open: nothing set
        assert accounts.opens_in() == {"b@example.com": browsers.DEFAULT}


@pytest.mark.parametrize("held", [False, True])
async def test_a_says_where_a_page_opens_was_not_kept_when_accounts_json_is_unreadable_or_held(held, fake_home,
                                                                                                 monkeypatch):
    """Unreadable: left as it is. Held by another tabmancer changing it (config.locked): left to that process,
    after ~75 ms (UI_TRIES). Said either way, as this sign-in still opens there."""
    from tabmancer import browsers
    from tabmancer.accountsview import AccountsDialog
    from tabmancer.accountwords import NOT_KEPT
    from tabmancer.browsers import Place

    claude_signed_in(fake_home, "a@example.com")
    path = config_dir() / accounts.KNOWN
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}" if held else "{cut short", encoding="utf-8")
    monkeypatch.setattr(browsers, "places", lambda: [Place(browsers.DEFAULT, "default browser"),
                                                     Place("chrome:private", "Chrome · private window", ("chrome",))])
    keep_opens_in, asked = accounts.keep_opens_in, []

    def keeps(email, place, tries=None):
        asked.append(tries)
        return keep_opens_in(email, place, tries)

    monkeypatch.setattr(accounts, "keep_opens_in", keeps)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("A")
        await wait_until(pilot, lambda: isinstance(app.screen, AccountsDialog), "the A dialog")
        with config.locked(accounts.KNOWN) if held else contextlib.nullcontext():
            before = path.read_text(encoding="utf-8")
            await pilot.press("right")  # another account's page: the private window, this time
            await wait_until(pilot, lambda: any(str(n.message) == NOT_KEPT for n in app._notifications), "the note")
            assert path.read_text(encoding="utf-8") == before
            assert held or before == "{cut short"
    assert asked == [config.UI_TRIES]  # on the UI thread: ~75 ms at most, not a second


async def test_the_same_email_in_another_organisation_frees_the_sessions_a_limit_stopped(fake_home, monkeypatch):
    """A Team seat at its limit, then signed in to a personal plan with the same email: the stopped
    sessions can go on, as with another email; and the top bar says which organisation."""
    from test_limits import stopped_at, write

    claude_in(fake_home)
    write(fake_home, "lim", stopped_at("You've hit your session limit · resets 11:59pm"))
    app = SessionPicker(days=14)
    async with app.run_test(size=(200, 44)) as pilot:
        await wait_until(pilot, lambda: "lim" in app.sessions and accounts.limited_on())
        assert app.signed_as == f"{ME}:{TEAM_A}" and accounts.limited_on() == {"lim": f"{ME}:{TEAM_A}"}
        assert not app.sessions["lim"].signed_in_again
        account = app.topbar.query_one("#account", Static)
        assert str(account.render()) == "s@example.com · Team"  # one organisation seen: no name needed
        claude_in(fake_home, org=MINE, kind="claude_max", name=MINE_NAME)
        os.utime(fake_home / ".claude.json", (1, 2))
        app.show_accounts()
        await pilot.pause(0.1)
        assert app.signed_as == f"{ME}:{MINE}" and app.sessions["lim"].signed_in_again
        assert accounts.limited_on() == {"lim": f"{ME}:{TEAM_A}"}
        app.show_accounts()  # the next look: the top bar names the organisation now both are known
        await pilot.pause(0.1)
        assert str(account.render()) == "s@example.com · personal · Max 5x"
        assert any("Signed in as s@example.com · personal" in saying.text for saying in app.mascot.bubbles)


async def test_a_lists_each_organisation_of_an_email_and_signs_in_with_that_email(fake_home, monkeypatch):
    from textual.widgets import OptionList

    from tabmancer import app as app_module
    from tabmancer.accountsview import AccountsDialog

    claude_in(fake_home)
    accounts.remember(Account("claude", "s@example.com", "Pro", ME, MINE, MINE_NAME, "claude_pro"),
                      "2026-11-22T10:00:00")
    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("A")
        await wait_until(pilot, lambda: isinstance(app.screen, AccountsDialog))
        options = app.screen.query_one(OptionList)
        ids = [options.get_option_at_index(i).id for i in range(options.option_count)]
        assert ids == [f"{ME}:{TEAM_A}", f"{ME}:{MINE}", "+"] and options.get_option_at_index(0).disabled
        said = [str(options.get_option_at_index(i).prompt) for i in range(2)]
        assert "Example Labs" in said[0] and "personal" in said[1]
        await pilot.press("enter")
        await wait_until(pilot, lambda: opened)
        assert opened[0].argv == ["claude", "auth", "login", "--email", "s@example.com"]
