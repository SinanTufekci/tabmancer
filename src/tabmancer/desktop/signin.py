"""A, in the window: the Claude accounts you use, to sign in with another one, as the terminal dashboard's A
dialog lists them (AccountsDialog: a row for each account seen and one for another account, where its page
opens, and the Claude Code folders with an account of their own). Its steps are accountwords.py's, one copy with the terminal's: the sign-in is
Claude Code's own (`claude auth login --email`, in a new tab), its page opening where you pick for that
account with ←/→ (browsers: a profile, a private window, or the browser as links open), kept at once.

What it reads (who is signed in, the accounts seen, the browsers' profile names, each account's last limits)
is read on a thread first (Accounts.fetch), and the sign-in runs on one (Accounts.sign_in), today's claude
update first when it is due, as the window's other tabs open: the window never waits on either.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import QLabel, QWidget

from .. import accounts, accountwords, actions, browsers, claudeupdate, errorlog, launch, usage
from ..accounts import Account, ClaudeProfile
from ..accountwords import ANOTHER
from ..browsers import DEFAULT, Place
from ..config import UI_TRIES
from . import look
from .house import Act, Card, Cell, Col, Field, House, Line, Pick, Rows, Titles, Twice, words
from .profile import ProfileDialog


@dataclass
class Seen:
    """What the dialog shows, read on a thread: who is signed in now, the accounts seen (the latest first,
    the one signed in now among them), where a sign-in page can open, where each email's was picked to,
    and each account's last limits reading (usage.last_by_account), by key."""

    current: Account | None
    seen: list[tuple[Account, str]]
    places: list[Place] = field(default_factory=list)
    picked: dict[str, str] = field(default_factory=dict)
    last: dict[str, tuple[datetime, list[usage.Limit]]] = field(default_factory=dict)


def read_seen() -> Seen:
    """As the terminal dashboard's A reads them; each module looked up when called (the demo stands in)."""
    current = accounts.claude()
    return Seen(current, accountwords.listed(current, accounts.known()), browsers.places(), accounts.opens_in(),
                usage.last_by_account())


def open_tabs(launches: list[launch.Launch]) -> list[str]:
    """New tabs, by launch.open_tabs as it is when called (the demo stands in for it)."""
    return launch.open_tabs(launches)


class Accounts(QObject):
    """A's reading and its sign-in, on threads of their own; back on the window's thread by a Signal.
    read: what the dialog shows (Seen; None when it could not be read, said first); said: words for Bit, for how long, and how loud. Over the demo, no
    claude update before the sign-in (its accounts are made up), and the tab said only by the demo's
    stand-in, which says what would have opened."""

    read = Signal(object)
    said = Signal(str, float, str)

    def __init__(self, parent: QObject, demo: bool = False) -> None:
        super().__init__(parent)
        self.demo = demo
        self.workers: list[threading.Thread] = []

    def fetch(self) -> None:
        self.start(self.fetch_now)

    def fetch_now(self) -> None:
        """Read, and answered whatever happens (read: None when it failed, said in red first), so the window's
        A is never left waiting for a read that died."""
        shown: Seen | None = None
        try:
            shown = read_seen()
        except Exception as error:  # noqa: BLE001 - said; A pressed again reads them again
            self.say(accountwords.read_failed_note(error))
        finally:
            self.send("read", shown)

    def sign_in(self, email: str, place: str, places: list[Place], folder: ClaudeProfile | None = None) -> None:
        """Claude Code's own sign-in in a new tab, its page where place says (accountwords.sign_in, which
        writes browsers' launcher; folder: in that Claude Code folder); said once the tab opened, or why it did not."""
        self.start(self.sign_in_now, email, place, list(places), folder)

    def sign_in_now(self, email: str, place: str, places: list[Place], folder: ClaudeProfile | None = None) -> None:
        if not self.demo:
            claudeupdate.before_opening(self.tell)
        said = accountwords.sign_in(email, place, places, open_tabs, demo=self.demo, folder=folder)
        if said is not None:
            self.say(said)

    def start(self, work: Callable[..., None], *args: object) -> None:
        self.workers = [thread for thread in self.workers if thread.is_alive()]
        name = getattr(work, "__name__", "accounts")
        thread = threading.Thread(target=errorlog.guarded, args=(f"desktop.signin.{name}", work, *args),
                                  kwargs={"failed": lambda error, path: self.say(actions.Note(
                                      errorlog.failed_words(name, error, path), "error", 15))},
                                  daemon=True, name="tabmancer-accounts")
        self.workers.append(thread)
        thread.start()

    def send(self, signal: str, *args: object) -> None:
        try:
            getattr(self, signal).emit(*args)
        except RuntimeError:
            pass  # the window has gone meanwhile

    def say(self, note: actions.Note) -> None:
        self.send("said", note.words, float(note.seconds or 4), note.severity)

    def tell(self, words: str) -> None:
        """claudeupdate's words while today's update runs, before the sign-in opens."""
        self.say(actions.Note(words, seconds=8))

    def settle(self, seconds: float = 10) -> None:
        for thread in list(self.workers):
            thread.join(seconds)


class AccountsLabel(QLabel):
    """The top bar's accounts: a click opens A, as a click on them does in the terminal dashboard."""

    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(look.ui_font(9.5))  # its plan in the window's font, its email in mono (main.parts_html)
        self.setStyleSheet(
            f"QLabel {{ color:{look.TEXT}; background:transparent; border-radius:{look.RADIUS_SMALL}px; padding: 1px 5px; }}"
            f"QLabel:hover {{ background:{look.RAISED}; }}"
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("A: the Claude accounts you use, to sign in with another one")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


class People(Rows):
    """The accounts: ↑↓ go past the one signed in now, and a click on it picks nothing: it is not one to pick."""

    def __init__(self, cols: tuple[Col, ...], accent: str, current: str) -> None:
        super().__init__(cols, accent)
        self.current, self.at = current, ""
        self.picked.connect(self.keep)

    def keep(self, key: str) -> None:
        if key == self.current:
            self.go_to(self.at)
        else:
            self.at = key

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
            return
        keys = [line.key for line in self.lines()]
        at = keys.index(self.at)
        self.go_to(next(key for key in (keys[(at + step * n) % len(keys)] for n in range(1, len(keys) + 1))
                        if key != self.current))


class AccountsDialog(House):
    """↑↓ pick an account (the one signed in now is not one to pick), ←/→ or a click where its page opens (kept at
    once, for its email), Enter (or a double click) signs in with it (chosen: the email, "" for another account; the
    place; the places), Esc leaves it. That switches: one account at a time. Under them, for two at once, the Claude Code
    folders with an account of their own ('claude_accounts'; in the code a profile, in words only a browser has one):
    Tab goes there, Enter or E changes one, S signs in to it (folder_chosen: as chosen, and the folder), R forgets one,
    + adds one. Never waited on."""

    chosen = Signal(str, str, object)
    folder_chosen = Signal(str, str, object, object)
    profiles_changed = Signal()

    def __init__(self, parent: QWidget, shown: Seen, stopped: int, accent: str) -> None:
        super().__init__(parent, accountwords.TITLE, accountwords.title_words(shown.current), bit="wave", wide=800,
                         accent=accent)
        self.current, self.seen, self.last = shown.current, shown.seen, shown.last
        # Where each one's page can open; with nothing but the system's own way, no choice to show.
        self.places = shown.places if len(shown.places) > 1 else []
        self.shared = accountwords.shared(shown.seen)  # shown with their organisation
        # option id -> the email it opens for, option id -> place id
        self.email, self.place = accountwords.opens_in(shown.seen, self.places, shown.picked)
        self.answered = False
        self.profiles: list[ClaudeProfile] = accounts.claude_profiles()
        self.lost: list[ClaudeProfile] | None = None  # the profiles before the last one forgotten, for Ctrl+Z
        self.people_card(stopped)
        self.profiles_card()
        self.close_btn = self.act("Close", "Esc", do=self.reject)
        self.sign_in_btn = self.act("Sign in", "Enter", "start", do=self.choose)
        for keys, do in (("E", self.edit_profile), ("S", self.sign_in_folder), ("R", self.forget.press), ("+", self.add_profile),
                         ("Ctrl+Z", self.undo)):
            QShortcut(QKeySequence(keys), self, do).setAutoRepeat(False)  # held, it is one press: R asks before it does
        self.finished.connect(self.deleteLater)
        self.show_profiles()
        self.show_picked()
        self.rows.setFocus()

    # --- the accounts

    def people_card(self, stopped: int) -> None:
        card = self.add(Card("Switch account", accountwords.SWITCH_ABOUT))
        cols = (Col("account", 206), Col("plan", 62), Col("last on", 94), Col("its limits then"))
        self.rows = card.rows(People(cols, self.accent, self.current.key if self.current is not None else ""))
        self.rows.fill([*(self.line(account, when) for account, when in self.seen),
                        Line(ANOTHER, (Cell("another account", bold=True), "", "", Cell("one not listed here", look.QUIET)))])
        self.rows.go_to(next(line.key for line in self.rows.lines() if line.key != self.rows.current))
        self.pick = Pick([(place.id, place.words) for place in self.places], DEFAULT, self.accent)
        self.pick.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the arrows stay with the accounts
        self.where = card.add(Field("Its page opens in", self.pick))
        self.where.setVisible(bool(self.places))
        self.kept_words = card.add(words(accountwords.kept_words(bool(self.places)), look.QUIET, 9))
        self.kept_words.setContentsMargins(9, 2, 9, 4)
        self.stopped = card.add(words(accountwords.stopped_words(stopped) if stopped else "", look.AMBER, 9.4))
        self.stopped.setContentsMargins(9, 4, 9, 4)
        self.stopped.setVisible(bool(stopped))
        self.rows.picked.connect(self.show_picked)
        self.rows.chosen.connect(self.choose_row)
        self.pick.changed.connect(self.place_picked)

    def line(self, account: Account, when: str) -> Line:
        now = self.is_current(account.key)
        ago = accountwords.seen_words(when).removeprefix("last on ")
        cells = (Cell(account.email, bold=True, mono=look.an_email(account.email)), Cell(account.plan, look.QUIET),
                 Cell("now", look.GREEN, bold=True) if now else Cell(ago, look.QUIET), self.limits(account.key))
        return Line(account.key, cells, sub=account.org_words() if account.email in self.shared else "")

    def limits(self, key: str) -> Cell:
        """How its limits stood when last read, red while one is full."""
        if key not in self.last:
            return Cell("not read yet", look.DIM)
        at, limits = self.last[key]
        now = datetime.now()
        full = any(limit.percent >= 100 and (limit.resets is None or limit.resets > now) for limit in limits)
        return Cell(usage.last_words(at, limits), look.RED if full else look.QUIET)

    def is_current(self, key: str) -> bool:
        return self.current is not None and key == self.current.key

    def show_picked(self, _key: str = "") -> None:
        """Where the picked one's page opens, and what Enter does."""
        self.forget.back()
        key = self.rows.at
        self.pick.value = self.place[key]
        self.pick.tell()
        self.pick.update()
        self.where.say(accountwords.place_about(self.place[key]))
        self.show_foot()

    def show_foot(self) -> None:
        key = self.rows.at
        named = accountwords.place_words(self.places, self.place[key])
        where = f", in {'your ' if self.place[key] == DEFAULT else ''}{named}" if self.places else ""
        self.tell(f"Opens Claude Code's sign-in{where}; you type the account there." if key == ANOTHER else
                  f"Opens Claude Code's sign-in for {self.email[key]}{where}.", look.GREEN,
                  "↑↓ account · " + ("←→ where its page opens · " if self.places else "") + "Tab two at once")

    def place_picked(self, place: str) -> None:
        ids = [one.id for one in self.places]
        self.turn_place(ids.index(place) - ids.index(self.place[self.rows.at]))

    def turn_place(self, step: int) -> None:
        """←/→: the next place for the picked account's page, its email's other organisations' too, kept for
        it at once (accounts.keep_opens_in), Esc or not; not kept (accounts.json unreadable, or held by
        another tabmancer past UI_TRIES), said under the places (this sign-in still opens there)."""
        if not self.places:
            return
        turned = accountwords.turn(self.place, self.email, self.rows.at, [place.id for place in self.places], step)
        kept = accounts.keep_opens_in(turned.email, turned.place, UI_TRIES)  # held: ~75 ms
        self.show_picked()
        if not kept:
            self.where.say(accountwords.NOT_KEPT, look.AMBER)
        if self.isVisible():
            self.fit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())  # what no list of it wants
        if step is None:
            super().keyPressEvent(event)
        else:
            self.turn_place(step)

    def choose_row(self, key: str) -> None:
        if not self.is_current(key):  # a double click on the one signed in now: nothing to sign in to
            self.rows.go_to(key)
            self.choose()

    def choose(self) -> None:
        """Enter: the picked account's sign-in asked for, once (the window opens it, on a thread)."""
        if self.answered:
            return
        self.answered = True
        key = self.rows.at
        email = "" if key == ANOTHER else self.email.get(key, key)
        self.accept()
        self.chosen.emit(email, self.place.get(key, DEFAULT), list(self.places))

    # --- two accounts at once: the folders with an account of their own

    def profiles_card(self) -> None:
        card = self.add(Card("Two accounts at once", accountwords.TWO_ABOUT))
        self.edit_btn, self.remove_btn = Act("Edit", "E"), Act("Remove", "R", "danger")
        self.add_btn, self.there_btn = Act("Add", "+"), Act("Sign in there", "S")
        for act, do in ((self.there_btn, self.sign_in_folder), (self.edit_btn, self.edit_profile), (self.remove_btn, None), (self.add_btn, self.add_profile)):
            card.top.addWidget(act)
            if do is not None:
                act.clicked.connect(lambda _=False, do=do: do())
        self.kept = Rows((Col("", 12), Col("name", 110), Col("folder", 220), Col("only for")), self.accent, most=5)
        self.kept_titles = Titles(self.kept, 0)
        self.none_kept = words(accountwords.TWO_WHY, look.QUIET, 9.4)
        self.none_kept.setContentsMargins(9, 2, 9, 6)
        self.folder_now, self.folder_line = words("", look.QUIET, 9.4), words("", look.TEXT, 9.2)
        self.folder_line.setFont(look.font(9.2))
        self.folder_line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)  # to copy it
        for part in (self.kept_titles, self.kept, self.none_kept, self.folder_now, self.folder_line):
            card.add(part)
        for part in (self.folder_now, self.folder_line):
            part.setContentsMargins(9, 2, 9, 2)
        self.forget = Twice(self, self.remove_btn, lambda: f"Really remove {self.profile().name}?" if self.profile() else "",
                            lambda: f"tabmancer forgets {self.profile().name}. Its folder and its sessions stay on the disk.",
                            self.remove_profile, self.show_profiles)
        self.kept.picked.connect(lambda _key: (self.forget.back(), self.show_folder()))
        self.kept.chosen.connect(lambda _key: self.edit_profile())

    def profile(self) -> ClaudeProfile | None:
        line = self.kept.line()
        return self.profiles[int(line.key)] if line is not None else None

    def show_folder(self) -> None:
        """Under the folders: whose account the picked one has, and the line that starts Claude Code on it."""
        one = self.profile()
        usual = one is not None and accounts.is_usual(one.dir)
        self.folder_now.setVisible(one is not None)
        for part in (self.folder_line, self.there_btn):  # the usual one's account is the card above's to switch
            part.setVisible(one is not None and not usual)
        if one is not None:
            self.folder_now.setText(accountwords.usual_words(one.name) if usual else
                                    accountwords.folder_words(one.name, accounts.claude_for_dir(one.dir)))
            self.folder_line.setText(accountwords.folder_line(one.dir))
        if self.isVisible():
            self.fit()

    def sign_in_folder(self) -> None:
        """S: Claude Code's sign-in in the picked folder, once: for the account it has, its page where that one's
        opens; for one it has none of yet, where another account's does."""
        one = self.profile()
        if one is None or accounts.is_usual(one.dir) or self.answered:
            return
        self.answered = True
        its = accounts.claude_for_dir(one.dir)
        self.accept()
        self.folder_chosen.emit(its.email if its is not None else "",
                                self.place.get(its.key if its is not None else ANOTHER, self.place[ANOTHER]),
                                list(self.places), one)

    def show_profiles(self) -> None:
        self.kept.fill([Line(str(at), (Cell("■", one.color or look.MUTED), Cell(one.name, bold=True),
                                       Cell(str(one.dir), look.QUIET, mono=True),
                                       Cell(", ".join(one.allowed_folders) or "any project", look.QUIET)))
                        for at, one in enumerate(self.profiles)])
        some = bool(self.profiles)
        for part in (self.kept, self.kept_titles, self.edit_btn, self.remove_btn):
            part.setVisible(some)
        self.none_kept.setVisible(not some)
        self.remove_btn.setText("Remove")
        self.show_folder()
        self.show_foot()

    def save_profiles(self, updated: list[ClaudeProfile]) -> None:
        accounts.save_claude_profiles(updated)
        self.profiles = accounts.claude_profiles()
        self.show_profiles()
        self.profiles_changed.emit()
        if self.isVisible():
            self.fit()

    def add_profile(self) -> None:
        self.ask_profile(None)

    def edit_profile(self) -> None:
        if self.profile() is not None:
            self.ask_profile(self.profile())

    def ask_profile(self, was: ClaudeProfile | None) -> None:
        asked = ProfileDialog(self, self.accent, profile=was, existing=self.profiles)
        asked.accepted.connect(lambda: self.take_profile(was, asked.result_profile))
        asked.open()

    def take_profile(self, was: ClaudeProfile | None, now: ClaudeProfile) -> None:
        self.lost = None
        self.save_profiles([now if one == was else one for one in self.profiles] if was is not None
                           else [*self.profiles, now])

    def remove_profile(self) -> None:
        gone, before = self.profile(), self.profiles
        self.save_profiles([one for one in before if one != gone])
        self.lost = before
        self.tell(f"{gone.name} is forgotten. Ctrl+Z brings it back.", look.QUIET)

    def undo(self) -> None:
        if self.lost is not None:
            back, self.lost = self.lost, None
            self.save_profiles(back)
            self.tell("It is back.", look.QUIET)
