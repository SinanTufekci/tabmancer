"""A, in the window (desktop/signin.py): the Claude accounts you use, read on a thread and listed as the terminal
dashboard's A dialog lists them, in accountwords.py's words; ←/→ picks where an account's sign-in page opens
(kept at once), and Enter opens Claude Code's own sign-in (`claude auth login --email`) in a new tab, on a
thread, its page where picked. Offscreen over the made-up world of `tabmancer --demo` (signed in as
you@example.com, the work account seen this morning, made-up browser profiles). Skipped without the desktop
extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import sys
import threading
import time
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QWidget
from test_desktop_front import read
from test_desktop_handover import until

from tabmancer import accounts, accountwords, browsers, claudeupdate, config, demo, launch, shutdowns, usage
from tabmancer import viewmodel as VM
from tabmancer.config import config_dir
from tabmancer.desktop import crewsession, frame, look, signin, unifiednew
from tabmancer.desktop.house import Cell
from tabmancer.desktop.signin import Accounts, AccountsDialog

WORK = demo._account(demo.WORK)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch) -> list:
    """The demo's made-up world; the tabs it would open are kept here (the list), none opens."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    monkeypatch.setattr(claudeupdate, "due", lambda today=None: False)
    opened: list = []
    monkeypatch.setattr(launch, "open_tabs", lambda launches, *rest: opened.extend(launches) or [])
    return opened


@pytest.fixture
def window(qapp, world):
    from tabmancer.desktop import main

    made = []

    def make():
        shown = main.MainWindow(start=False)
        shown.resize(1500, 950)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)
        made.append(shown)
        read(qapp, shown)
        return shown

    yield make
    for shown in made:
        shown.settle()
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def shown_dialogs(shown) -> list[AccountsDialog]:
    return [d for d in shown.findChildren(AccountsDialog) if d.isVisible()]


def press_a(qapp, shown) -> AccountsDialog:
    shown.actions_by_key["A"].trigger()
    until(qapp, lambda: shown_dialogs(shown))  # read on a thread first
    (asked,) = shown_dialogs(shown)
    return asked


def press(qapp, asked: AccountsDialog, *keys: Qt.Key) -> None:
    for key in keys:
        QTest.keyClick(asked.rows, key)  # they have the focus
        qapp.processEvents()


def ids(asked: AccountsDialog) -> list[str]:
    return [line.key for line in asked.rows.lines()]


def picked(asked: AccountsDialog) -> int:
    assert asked.rows.line().key == asked.rows.at
    return ids(asked).index(asked.rows.at)


def cells(asked: AccountsDialog, at: int) -> list[str]:
    return [cell.words if isinstance(cell, Cell) else cell for cell in asked.rows.lines()[at].cells]


def opens(asked: AccountsDialog) -> str:
    """Where the picked one's page opens, as the lit choice says it."""
    return dict(asked.pick.choices)[asked.pick.value]


def not_kept(asked: AccountsDialog) -> bool:
    return asked.where.about.text() == accountwords.NOT_KEPT


def click(asked: AccountsDialog, at: int, twice: bool = False) -> None:
    spot = asked.rows.visualRect(asked.rows.model().index(at, 0)).center()
    (QTest.mouseDClick if twice else QTest.mouseClick)(asked.rows.viewport(), Qt.MouseButton.LeftButton, pos=spot)


def signed_in(qapp, shown, world: list, count: int = 1) -> None:
    until(qapp, lambda: len(world) >= count)
    shown.settle()
    qapp.processEvents()


def test_a_lists_each_account_with_its_plan_when_it_was_last_on_and_its_limits_then(qapp, window, world):
    shown = window()
    asked = press_a(qapp, shown)
    reading = signin.read_seen()
    you = reading.current
    assert you is not None and you.email == "you@example.com" and you.plan == "Max 5x"
    assert ids(asked) == [you.key, WORK.key, accountwords.ANOTHER] and asked.isModal()
    assert accounts.opens_in() == {}  # nothing picked yet: the profile syncing with its email, a guess
    assert cells(asked, 0)[:3] == ["you@example.com", "Max 5x", "now"]
    when = accountwords.seen_words(reading.seen[1][1]).removeprefix("last on ")
    assert when and cells(asked, 1)[:3] == [WORK.email, WORK.plan, when]
    hours, week = usage.window_words(reading.last[WORK.key][1])
    assert cells(asked, 1)[3:] == [hours[0], week[0]] and hours[0] == "reset since"  # its last limits
    assert week[0].startswith("47% · resets ")  # when its week starts anew too, not only of a full one
    assert picked(asked) == 1 and opens(asked) == "Chrome · Work"  # the first one to switch to: not the one signed in now
    assert asked.about.text() == "signed in as you@example.com"
    assert asked.now.text() == f"Opens Claude Code's sign-in for {WORK.email}, in Chrome · Work."
    stopped = sum(1 for s in shown.snap.sessions.values() if VM.at_limit(s))  # the demo's two: c continues them here
    assert asked.stopped.text() == accountwords.stopped_words(stopped) and asked.stopped.isVisible()
    assert [words for _, words in asked.pick.choices] == [place.words for place in browsers.places()]
    press(qapp, asked, Qt.Key.Key_Down)
    assert opens(asked) == "default browser" and "you type the account there" in asked.now.text()
    press(qapp, asked, Qt.Key.Key_Escape)
    shown.account.mousePressEvent(QMouseEvent(  # the top bar's accounts, clicked: A too
        QMouseEvent.Type.MouseButtonPress, QPointF(4, 4), QPointF(4, 4), Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    until(qapp, lambda: shown_dialogs(shown))
    assert world == []


def test_the_arrows_pick_past_the_account_signed_in_now_and_where_its_page_opens_is_kept_at_once(qapp, window, world):
    shown = window()
    asked = press_a(qapp, shown)
    press(qapp, asked, Qt.Key.Key_Down)
    assert picked(asked) == 2
    press(qapp, asked, Qt.Key.Key_Down)  # round, past the one signed in now
    assert picked(asked) == 1
    press(qapp, asked, Qt.Key.Key_Up, Qt.Key.Key_Up)
    assert picked(asked) == 1
    click(asked, 0)  # a click on the one signed in now picks nothing
    assert picked(asked) == 1
    press(qapp, asked, Qt.Key.Key_Right)  # Chrome · Work, then the private window
    assert opens(asked) == "Chrome · private window" and "asks you to sign in" in asked.where.about.text()
    assert accounts.opens_in() == {"you@work.example.com": "chrome:private"}  # kept at once, Esc or not
    press(qapp, asked, Qt.Key.Key_Left, Qt.Key.Key_Left)
    assert accounts.opens_in() == {"you@work.example.com": "chrome:Default"}
    for at in (0, 1):  # and by a click, the default browser's too
        QTest.mouseClick(asked.pick, Qt.MouseButton.LeftButton, pos=asked.pick.places()[at][2].center().toPoint())
        assert accounts.opens_in() == {"you@work.example.com": browsers.places()[at].id} and picked(asked) == 1
    press(qapp, asked, Qt.Key.Key_Escape)
    shown.settle()
    assert shown_dialogs(shown) == [] and world == []  # nothing signed in
    asked = press_a(qapp, shown)  # the next time: as picked
    assert opens(asked) == "Chrome · Personal"
    press(qapp, asked, Qt.Key.Key_Escape)


def test_a_place_not_kept_is_said_in_the_dialog_and_accounts_json_left_as_it_is(qapp, window, world):
    shown = window()
    path = config_dir() / accounts.KNOWN
    path.write_text("{cut short", encoding="utf-8")
    asked = press_a(qapp, shown)
    assert len(ids(asked)) == 2 and ids(asked)[1] == accountwords.ANOTHER and not_kept(asked) is False
    press(qapp, asked, Qt.Key.Key_Right)  # another account's page: Chrome · Personal, this time
    assert not_kept(asked) and look.AMBER in asked.where.about.styleSheet() and opens(asked) == "Chrome · Personal"
    assert path.read_text(encoding="utf-8") == "{cut short"
    path.unlink()
    press(qapp, asked, Qt.Key.Key_Right)  # kept now: said no more
    assert not not_kept(asked) and accounts.opens_in() == {accounts.ANY_OTHER: "chrome:Profile 1"}
    press(qapp, asked, Qt.Key.Key_Escape)


def test_a_place_turned_while_another_tabmancer_changes_accounts_json_waits_a_moment_and_says_not_kept(
        qapp, window, world, monkeypatch):
    """Its read-then-write is one process's at a time (config.locked): held by another, ←/→ waits ~75 ms
    (UI_TRIES), not a second, and says it was not kept, the file left as that process writes it."""
    shown = window()
    asked = press_a(qapp, shown)
    path = config_dir() / accounts.KNOWN
    before = path.read_text(encoding="utf-8")
    waits: list[float] = []
    monkeypatch.setattr(config, "time", SimpleNamespace(time=time.time, sleep=waits.append))  # config's clock only
    with config.locked(accounts.KNOWN):  # another window, or the terminal, changing it
        press(qapp, asked, Qt.Key.Key_Right)
    assert not_kept(asked) and waits == [config.BUSY_WAIT] * (config.UI_TRIES - 1)
    # The work account's page, from its own profile (Chrome · Work) to the private window, for this sign-in.
    assert asked.rows.at == WORK.key and opens(asked) == "Chrome · private window"
    assert path.read_text(encoding="utf-8") == before
    press(qapp, asked, Qt.Key.Key_Right)  # let go of: kept, said no more
    assert not not_kept(asked) and accounts.opens_in() == {WORK.email: browsers.DEFAULT}
    press(qapp, asked, Qt.Key.Key_Escape)


def test_enter_opens_claude_codes_own_sign_in_where_its_page_was_picked_once(qapp, window, world):
    shown = window()
    asked = press_a(qapp, shown)
    press(qapp, asked, Qt.Key.Key_Return)
    asked.choose()  # once is enough
    signed_in(qapp, shown, world)
    (login,) = world
    assert login.argv == ["claude", "auth", "login", "--email", "you@work.example.com"]  # its own sign-in
    env = dict(login.env)
    assert env[browsers.PLACE] == "chrome:Profile 1"  # the profile syncing with its email: a guess
    assert env["BROWSER"].endswith(("open-in.cmd", "open-in.sh"))
    assert shown.bit_line.text() == ("Signing in as you@work.example.com in a new tab: finish it in Chrome · Work. "
                                     "The top bar says when it is done.")
    asked = press_a(qapp, shown)
    click(asked, 2, twice=True)  # a double click on another account: opens as links do
    signed_in(qapp, shown, world, 2)
    assert world[1].argv == ["claude", "auth", "login"] and world[1].env == ()
    assert shown.bit_line.text().startswith("Signing in in a new tab: finish it in your browser.")


def test_the_window_settles_a_sign_in_under_way_as_it_does_its_other_threads(qapp, window, world, monkeypatch):
    shown = window()
    real = accountwords.signing_in_note

    def slow(*args):
        time.sleep(0.5)  # the tab opened, its words not said yet
        return real(*args)

    monkeypatch.setattr(accountwords, "signing_in_note", slow)
    press(qapp, press_a(qapp, shown), Qt.Key.Key_Return)
    until(qapp, lambda: world)
    shown.settle()  # as on closing: the sign-in's thread is waited for
    qapp.processEvents()
    assert shown.bit_line.text().startswith("Signing in as you@work.example.com")

def test_a_tab_that_cannot_open_is_said_and_with_no_terminal_the_command_is_given(qapp, window, monkeypatch):
    shown = window()

    def refused(launches):
        raise OSError("no such terminal")

    monkeypatch.setattr(launch, "open_tabs", refused)
    press(qapp, press_a(qapp, shown), Qt.Key.Key_Return)
    until(qapp, lambda: "Could not open" in shown.bit_line.text())
    assert shown.bit_line.text() == "Could not open the tab: no such terminal"
    assert look.RED in shown.bit_line.styleSheet()
    monkeypatch.setattr(launch, "open_tabs", lambda launches: ["claude auth login --email you@work.example.com"])
    press(qapp, press_a(qapp, shown), Qt.Key.Key_Return)
    until(qapp, lambda: "No terminal" in shown.bit_line.text())
    assert shown.bit_line.text() == ("No terminal to open it in. Run it yourself: "
                                     "claude auth login --email you@work.example.com")


def test_accounts_that_cannot_be_read_are_said_in_red_and_a_pressed_again_reads_them_again(qapp, window, monkeypatch):
    """A file A reads, broken (a raise on its thread): said, no dialog, and A not left waiting for it for the
    window's life."""
    shown = window()
    read_seen = signin.read_seen

    def broken() -> signin.Seen:
        raise ValueError("made-up broken file")

    monkeypatch.setattr(signin, "read_seen", broken)
    raised: list = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: raised.append(error))  # a slot's raise, kept
    shown.actions_by_key["A"].trigger()
    until(qapp, lambda: "Could not read" in shown.bit_line.text())
    shown.signin.settle()
    qapp.processEvents()
    assert shown.bit_line.text() == "Could not read the Claude accounts: made-up broken file"
    assert look.RED in shown.bit_line.styleSheet() and not shown_dialogs(shown) and not shown.reading_accounts
    assert not raised
    monkeypatch.setattr(signin, "read_seen", read_seen)  # mended
    press(qapp, press_a(qapp, shown), Qt.Key.Key_Escape)


def test_the_sessions_stopped_at_a_limit_are_counted_as_c_continues_them_here(qapp, window, monkeypatch):
    from tabmancer.desktop import main

    shown = window()
    stopped = sum(1 for s in shown.snap.sessions.values() if VM.at_limit(s))
    assert stopped and "c" in main.HERE
    asked = press_a(qapp, shown)
    assert asked.stopped.text() == accountwords.stopped_words(stopped) and asked.stopped.isVisible()
    press(qapp, asked, Qt.Key.Key_Escape)
    monkeypatch.setattr(main, "HERE", main.HERE - {"c"})  # were c the terminal's only: not counted here
    asked = press_a(qapp, shown)
    assert not asked.stopped.isVisible()
    press(qapp, asked, Qt.Key.Key_Escape)


def test_a_twice_before_the_accounts_are_read_opens_one_dialog(qapp, window, monkeypatch):
    shown = window()
    gate = threading.Event()
    real = signin.read_seen

    def slow():
        gate.wait(10)
        return real()

    monkeypatch.setattr(signin, "read_seen", slow)
    shown.actions_by_key["A"].trigger()
    shown.actions_by_key["A"].trigger()
    gate.set()
    until(qapp, lambda: shown_dialogs(shown))
    shown.settle()
    qapp.processEvents()
    assert len(shown_dialogs(shown)) == 1 and not shown.reading_accounts


def test_a_click_on_the_limits_in_the_top_bar_opens_the_accounts(qapp, window):
    shown = window()
    shown.canvas.top_hud.usage_clicked.emit()
    until(qapp, lambda: shown_dialogs(shown))
    assert isinstance(shown_dialogs(shown)[0], AccountsDialog)


def test_the_sign_in_waits_for_todays_claude_update_and_the_demo_says_only_what_would_have_opened(qapp, monkeypatch):
    ran, said, opened = [], [], []
    monkeypatch.setattr(claudeupdate, "before_opening", lambda say=None: ran.append(say))
    monkeypatch.setattr(launch, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(browsers, "launcher", lambda: Path("open-in.cmd"))
    for is_demo in (False, True):
        asked = Accounts(qapp, demo=is_demo)
        asked.said.connect(lambda words, seconds, severity: said.append(words))
        asked.sign_in_now("b@example.com", browsers.DEFAULT, [])
        asked.deleteLater()
    assert len(ran) == 1 and len(opened) == 2  # the demo's accounts are made up: no update for them
    assert said == [("Signing in as b@example.com in a new tab: finish it in your browser. The top bar says when "
                     "it is done.")]  # the demo's stand-in says what would have opened, not this
    qapp.processEvents()


def test_an_email_in_two_organisations_is_listed_once_for_each_and_opens_in_one_place(qapp):
    from tabmancer.accounts import Account

    holder = QWidget()
    labs = Account("claude", "s@example.com", "Team", "me", "org-labs", "Example Labs", "claude_team")
    mine = Account("claude", "s@example.com", "Pro", "me", "org-mine", "s@example.com's Organization", "claude_pro")
    places = [browsers.Place(browsers.DEFAULT, "default browser"),
              browsers.Place("chrome:Default", "Chrome · Personal", ("chrome",)),
              browsers.Place("chrome:private", "Chrome · private window", ("chrome", "--incognito"))]
    seen = [(labs, "2026-11-22T10:00:00"), (mine, "2026-11-21T09:00:00")]
    asked = AccountsDialog(holder, signin.Seen(None, seen, places, {}, {}), 0, look.GREEN)  # signed in to none
    chosen: list = []
    asked.chosen.connect(lambda *given: chosen.append(given))
    asked.open()
    assert asked.about.text() == "not signed in" and picked(asked) == 0
    assert [line.sub for line in asked.rows.lines()] == ["Example Labs", "personal", ""]
    press(qapp, asked, Qt.Key.Key_Right)
    assert opens(asked) == "Chrome · Personal"
    press(qapp, asked, Qt.Key.Key_Down)  # the same sign-in page: its other organisation opens there too
    assert opens(asked) == "Chrome · Personal"
    assert accounts.opens_in() == {"s@example.com": "chrome:Default"}
    click(asked, 1, twice=True)
    asked.choose()  # once is enough
    assert chosen == [("s@example.com", "chrome:Default", places)] and asked.result() == QDialog.DialogCode.Accepted
    holder.deleteLater()
    qapp.processEvents()


def test_with_no_browser_but_the_systems_own_way_there_is_no_place_to_pick(qapp):
    from tabmancer.accounts import Account

    holder = QWidget()
    now = Account("claude", "a@example.com", "Pro", "a", "org-a", "", "claude_pro")
    other = Account("claude", "b@example.com", "Team", "b", "org-b", "Example Labs", "claude_team")
    only = [browsers.Place(browsers.DEFAULT, "default browser")]
    asked = AccountsDialog(holder, signin.Seen(now, [(now, ""), (other, "2026-11-22T10:00:00")], only, {}, {}), 0,
                           look.GREEN)
    chosen: list = []
    asked.chosen.connect(lambda *given: chosen.append(given))
    asked.open()
    assert "←→" not in asked.keys.text() and not asked.where.isVisible() and not asked.stopped.isVisible()
    assert asked.now.text() == "Opens Claude Code's sign-in for b@example.com."
    press(qapp, asked, Qt.Key.Key_Right)
    assert accounts.opens_in() == {}  # nothing to pick, nothing kept
    click(asked, 0, twice=True)  # a double click on the one signed in now: nothing to sign in to
    assert chosen == [] and asked.isVisible()  # not answered
    press(qapp, asked, Qt.Key.Key_Return)
    assert chosen == [("b@example.com", browsers.DEFAULT, [])]
    holder.deleteLater()
    qapp.processEvents()


def test_new_session_leads_to_where_another_account_is_added_and_stays(qapp, window, world, tmp_path):
    shown = window()
    shown.new_sessions_key()
    (new,) = [d for d in shown.findChildren(unifiednew.UnifiedNewDialog) if d.isVisible()]
    row = new.account
    assert new.card.shown_rows()[:2] == ["cli", "account"] and row.shown("") == "you@example.com"
    assert row.about[1] == accountwords.OTHER_WHY and row.door == accountwords.OTHER_DOOR
    new.prompt.setPlainText("Add a gift card field")
    row.setFocus()
    QTest.keyClick(row, Qt.Key.Key_Right)  # an arrow opens nothing
    qapp.processEvents()
    assert not shown.reading_accounts
    row.grab()
    QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=row.spots[crewsession.DOOR].center().toPoint())
    until(qapp, lambda: new.findChildren(AccountsDialog))
    (asked,) = new.findChildren(AccountsDialog)
    asked.save_profiles([accounts.ClaudeProfile("Work", tmp_path / "work")])
    asked.reject()
    qapp.processEvents()
    assert new.isVisible() and new.prompt.toPlainText() == "Add a gift card field"
    assert row.door == "" and [row.shown(word) for word in row.words_] == ["your usual", "Work"]
    assert row.about[0] == "you@example.com"  # the usual one stays picked
    row.setFocus()
    QTest.keyClick(row, Qt.Key.Key_Right)
    assert "Nobody is signed in there yet" in row.about[0]
    new.reject()
    press_a(qapp, shown).reject()  # A alone is the dashboard's, as ever


def test_new_session_says_who_is_signed_in_once_you_are_back_at_it(qapp, window, world, monkeypatch):
    shown = window()
    shown.new_sessions_key()
    (new,) = [d for d in shown.findChildren(unifiednew.UnifiedNewDialog) if d.isVisible()]
    was = accounts.claude()
    monkeypatch.setattr(accounts, "known", lambda: [(WORK, ""), (was, "")])  # the dashboard has seen both by then
    monkeypatch.setattr(accounts, "claude", lambda: WORK)
    monkeypatch.setattr(new, "isActiveWindow", lambda: True)
    QApplication.sendEvent(new, QEvent(QEvent.Type.ActivationChange))
    assert new.account.shown("") == WORK.email
    new.reject()


def test_with_one_account_ever_seen_new_session_says_nothing_of_it(qapp, window, world, monkeypatch):
    monkeypatch.setattr(accounts, "known", lambda: [(accounts.claude(), "")])
    shown = window()
    shown.new_sessions_key()
    (new,) = [d for d in shown.findChildren(unifiednew.UnifiedNewDialog) if d.isVisible()]
    assert "account" not in new.card.shown_rows()
    new.reject()
