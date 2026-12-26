"""A, in the window: the Claude accounts you use, to sign in with another one, as the terminal dashboard's A
dialog lists them (AccountsDialog: a heading, a row for each account seen and one for another account, a
note and the keys). Its words and steps are accountwords.py's, one copy with the terminal's: the sign-in is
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
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import accounts, accountwords, actions, browsers, claudeupdate, errorlog, launch, usage
from ..accounts import Account, ClaudeProfile
from ..accountwords import ANOTHER
from ..browsers import DEFAULT, Place
from ..config import UI_TRIES
from ..teamwords import Part
from . import look
from .clisettings import PickRow, parts_html
from .formparts import fit_height, keys_html
from .handover import label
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

    def sign_in(self, email: str, place: str, places: list[Place]) -> None:
        """Claude Code's own sign-in in a new tab, its page where place says (accountwords.sign_in, which
        writes browsers' launcher); said once the tab opened, or why it did not."""
        self.start(self.sign_in_now, email, place, list(places))

    def sign_in_now(self, email: str, place: str, places: list[Place]) -> None:
        if not self.demo:
            claudeupdate.before_opening(self.tell)
        said = accountwords.sign_in(email, place, places, open_tabs, demo=self.demo)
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


def heading_html(words: str) -> str:
    """'signed in as you@example.com': the words muted, the email in mono."""
    said, _, email = words.rpartition(" ")
    if not look.an_email(email):
        return look.span(words, look.MUTED)
    return look.span(f"{said} ", look.MUTED) + look.span(email, look.MUTED, mono=True)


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


def _btn_css(accent: str = "", primary: bool = False, danger: bool = False) -> str:
    if primary and accent:
        return look.button_qss("primary", accent, pad="5px 14px")
    if danger:
        return look.button_qss("danger", accent or look.ACCENT, pad="3px 9px")
    return look.button_qss("secondary", accent or look.ACCENT, pad="4px 10px")


class AccountsDialog(QDialog):
    """↑↓ pick an account (the one signed in now is not one to pick), ←/→ where its page opens (kept at once,
    for its email), Enter (or a double click) signs in with it (chosen: the email, "" for another account; the
    place; the places), Esc leaves it. Window-modal, never waited on."""

    chosen = Signal(str, str, object)
    profiles_changed = Signal()

    def __init__(self, parent: QWidget, shown: Seen, stopped: int, accent: str) -> None:
        super().__init__(parent)
        self.current, self.seen, self.last = shown.current, shown.seen, shown.last
        # Where each one's page can open; with nothing but the system's own way, no choice to show.
        self.places = shown.places if len(shown.places) > 1 else []
        self.shared = accountwords.shared(shown.seen)  # shown with their organisation
        # option id -> the email it opens for, option id -> place id
        self.email, self.place = accountwords.opens_in(shown.seen, self.places, shown.picked)
        self.ids = [account.key for account, _ in shown.seen] + [ANOTHER]
        self.accent = accent
        self.answered = False
        self.at = next((at for at, key in enumerate(self.ids) if not self.is_current(key)), len(self.ids) - 1)
        self.setWindowTitle(accountwords.TITLE)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(720)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the keys are the dialog's: nothing in it takes the focus
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        self.heading = label(look.span(accountwords.TITLE, f"bold {look.TEXT}") + "&nbsp;&nbsp;"
                             + heading_html(accountwords.title_words(self.current)))
        box.addWidget(self.heading)
        listed = QFrame()
        listed.setObjectName("listed")
        rows = QVBoxLayout(listed)
        rows.setContentsMargins(0, 4, 0, 4)
        rows.setSpacing(2)
        self.rows: list[PickRow] = []  # a click picks an account, a double click signs in with it
        for at, key in enumerate(self.ids):
            row = PickRow(at)
            if self.is_current(key):
                row.setCursor(Qt.CursorShape.ArrowCursor)
            row.clicked.connect(self.click)
            row.chosen.connect(self.double_click)
            rows.addWidget(row)
            self.rows.append(row)
        box.addWidget(listed)
        self.note = label(look.span(accountwords.note(bool(self.places), stopped), look.MUTED), wrap=True)
        box.addWidget(self.note)
        self.not_kept = label(look.span(accountwords.NOT_KEPT, look.AMBER), wrap=True)  # ←/→ not kept: said here
        self.not_kept.setVisible(False)
        box.addWidget(self.not_kept)

        # Claude config-dir profiles (claude_accounts) management card
        self.profiles: list[ClaudeProfile] = accounts.claude_profiles()
        self.profile_rows: list[QFrame] = []
        profiles_card = QFrame()
        profiles_card.setObjectName("profiles-card")
        p_col = QVBoxLayout(profiles_card)
        p_col.setContentsMargins(12, 10, 12, 10)
        p_col.setSpacing(6)
        p_head = QHBoxLayout()
        p_head.setContentsMargins(0, 0, 0, 0)
        p_head.setSpacing(6)
        p_title = QLabel("CLAUDE CONFIG-DIR PROFILES")
        p_title.setFont(look.font(8.0, bold=True))
        p_title.setStyleSheet(f"color: {look.MUTED}; letter-spacing: 0.6px; background: transparent;")
        p_tag = QLabel("claude_accounts")
        p_tag.setFont(look.font(7.8))
        p_tag.setStyleSheet(f"color: {look.DIM}; background: transparent;")
        self.add_profile_btn = QPushButton("+ Add profile")
        self.add_profile_btn.setObjectName("add-profile-btn")
        self.add_profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_profile_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_profile_btn.setFont(look.ui_font(8.4, bold=True))
        self.add_profile_btn.setStyleSheet(_btn_css(accent))
        self.add_profile_btn.clicked.connect(self.add_profile)
        p_head.addWidget(p_title)
        p_head.addWidget(p_tag)
        p_head.addStretch(1)
        p_head.addWidget(self.add_profile_btn)
        p_col.addLayout(p_head)

        self.profiles_scroll = QScrollArea()
        self.profiles_scroll.setObjectName("profiles-scroll")
        self.profiles_scroll.setWidgetResizable(True)
        self.profiles_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.profiles_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.profiles_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.profiles_scroll.setStyleSheet("QScrollArea#profiles-scroll { background: transparent; border: none; }")
        profiles_host = QWidget()
        profiles_host.setStyleSheet("background: transparent;")
        self.profiles_box = QVBoxLayout(profiles_host)
        self.profiles_box.setContentsMargins(0, 0, 0, 0)
        self.profiles_box.setSpacing(4)
        self.profiles_scroll.setWidget(profiles_host)
        p_col.addWidget(self.profiles_scroll)

        self.profiles_empty = QLabel(
            "No config-dir profiles configured yet — add separate CLAUDE_CONFIG_DIR folders to track & resume across accounts."
        )
        self.profiles_empty.setWordWrap(True)
        self.profiles_empty.setFont(look.ui_font(8.4))
        self.profiles_empty.setStyleSheet(f"color: {look.DIM}; background: transparent; padding: 2px 0px;")
        p_col.addWidget(self.profiles_empty)
        box.addWidget(profiles_card)

        foot_rule = QFrame()
        foot_rule.setFixedHeight(1)
        foot_rule.setStyleSheet(f"background: {look.LINE}; border: none;")
        box.addWidget(foot_rule)

        dlg_actions = QHBoxLayout()
        dlg_actions.setContentsMargins(0, 4, 0, 0)
        dlg_actions.setSpacing(8)
        self.keys = label(keys_html(accountwords.key_pairs(bool(self.places))))
        self.close_btn = QPushButton("Close")
        self.close_btn.setObjectName("accounts-close-btn")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.setFont(look.ui_font(9))
        self.close_btn.setStyleSheet(look.button_qss("secondary", accent, pad="5px 12px"))
        self.close_btn.clicked.connect(self.reject)
        self.sign_in_btn = QPushButton("Sign in  Enter")
        self.sign_in_btn.setObjectName("accounts-signin-btn")
        self.sign_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sign_in_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sign_in_btn.setFont(look.ui_font(9, bold=True))
        self.sign_in_btn.setStyleSheet(look.button_qss("primary", accent, pad="5px 14px"))
        self.sign_in_btn.clicked.connect(self.choose)
        dlg_actions.addWidget(self.keys)
        dlg_actions.addStretch(1)
        dlg_actions.addWidget(self.close_btn)
        dlg_actions.addWidget(self.sign_in_btn)
        box.addLayout(dlg_actions)

        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; }}"
            f"{look.card_qss('listed')}"
            f"{look.card_qss('profiles-card')}"
        )
        self._rebuild_profiles()
        self.finished.connect(self.deleteLater)
        fit_height(self)  # its picked row's lines whole at its smallest
        self.draw()

    def _rebuild_profiles(self) -> None:
        while self.profiles_box.count():
            child = self.profiles_box.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.profile_rows = []
        has_profiles = bool(self.profiles)
        self.profiles_empty.setVisible(not has_profiles)
        self.profiles_scroll.setVisible(has_profiles)
        for idx, prof in enumerate(self.profiles):
            row = QFrame()
            row.setObjectName("profile-row")
            row.setStyleSheet(
                f"QFrame#profile-row {{ background: {look.RAISED}; border: 1px solid {look.LINE};"
                f" border-radius: {look.RADIUS_SMALL}px; }}"
            )
            outer = QHBoxLayout(row)
            outer.setContentsMargins(9, 6, 8, 6)
            outer.setSpacing(8)

            dot_col = prof.color or self.accent
            dot = QLabel("●")
            dot.setFont(look.font(9.5))
            dot.setStyleSheet(f"color: {dot_col}; background: transparent;")
            outer.addWidget(dot)

            info = QVBoxLayout()
            info.setContentsMargins(0, 0, 0, 0)
            info.setSpacing(1)
            top = QHBoxLayout()
            top.setContentsMargins(0, 0, 0, 0)
            top.setSpacing(8)
            name_lbl = QLabel(prof.name)
            name_lbl.setFont(look.ui_font(9.0, bold=True))
            name_lbl.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
            dir_lbl = QLabel(str(prof.dir))
            dir_lbl.setFont(look.font(8.2))
            dir_lbl.setStyleSheet(f"color: {look.MUTED}; background: transparent;")
            dir_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            dir_lbl.setToolTip(str(prof.dir))
            top.addWidget(name_lbl)
            top.addWidget(dir_lbl, 1)
            info.addLayout(top)
            if prof.allowed_folders:
                allowed_txt = "allowed: " + ", ".join(prof.allowed_folders)
                allowed_lbl = QLabel(allowed_txt)
                allowed_lbl.setFont(look.font(7.8))
                allowed_lbl.setStyleSheet(f"color: {look.DIM}; background: transparent;")
                allowed_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                allowed_lbl.setToolTip("\n".join(prof.allowed_folders))
                info.addWidget(allowed_lbl)
            outer.addLayout(info, 1)

            edit_btn = QPushButton("Edit")
            edit_btn.setObjectName("profile-edit-btn")
            edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            edit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            edit_btn.setFont(look.ui_font(8.2))
            edit_btn.setStyleSheet(_btn_css(self.accent))
            edit_btn.clicked.connect(lambda _=False, i=idx: self.edit_profile(i))

            rem_btn = QPushButton("Remove")
            rem_btn.setObjectName("profile-remove-btn")
            rem_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rem_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            rem_btn.setFont(look.ui_font(8.2))
            rem_btn.setStyleSheet(_btn_css(danger=True))
            rem_btn.clicked.connect(lambda _=False, i=idx: self.remove_profile(i))

            outer.addWidget(edit_btn)
            outer.addWidget(rem_btn)
            self.profiles_box.addWidget(row)
            self.profile_rows.append(row)
        if has_profiles:
            self.profiles_box.activate()
            host = self.profiles_scroll.widget()
            content_h = max(40, host.sizeHint().height() if host is not None else 40)
            self.profiles_scroll.setFixedHeight(min(content_h, 220))
        else:
            self.profiles_scroll.setFixedHeight(0)
        self.adjustSize()

    def _save_and_refresh_profiles(self, updated: list[ClaudeProfile]) -> None:
        accounts.save_claude_profiles(updated)
        self.profiles = accounts.claude_profiles()
        self._rebuild_profiles()
        self.profiles_changed.emit()

    def add_profile(self) -> ClaudeProfile | None:
        dlg = ProfileDialog(self, self.accent, existing=self.profiles)
        try:
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_profile is not None:
                self._save_and_refresh_profiles([*self.profiles, dlg.result_profile])
                return dlg.result_profile
            return None
        finally:
            dlg.deleteLater()

    def edit_profile(self, index: int) -> ClaudeProfile | None:
        if not (0 <= index < len(self.profiles)):
            return None
        dlg = ProfileDialog(self, self.accent, profile=self.profiles[index], existing=self.profiles)
        try:
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_profile is not None:
                updated = [
                    dlg.result_profile if i == index else p
                    for i, p in enumerate(self.profiles)
                ]
                self._save_and_refresh_profiles(updated)
                return dlg.result_profile
            return None
        finally:
            dlg.deleteLater()

    def remove_profile(self, index: int) -> bool:
        if not (0 <= index < len(self.profiles)):
            return False
        updated = [p for i, p in enumerate(self.profiles) if i != index]
        self._save_and_refresh_profiles(updated)
        return True

    def is_current(self, key: str) -> bool:
        return self.current is not None and key == self.current.key

    def parts(self, key: str) -> list[Part]:
        where = accountwords.place_words(self.places, self.place[key]) if self.places else ""
        if key == ANOTHER:
            return accountwords.another_parts(where)
        account, when = next((a, w) for a, w in self.seen if a.key == key)
        return accountwords.option_parts(account, when, current=self.is_current(key),
                                         shared=account.email in self.shared, last=self.last.get(key), place=where)

    def draw(self) -> None:
        """Each account's row as the terminal's dialog words it, the picked one lit."""
        for at, (key, row) in enumerate(zip(self.ids, self.rows, strict=True)):
            row.setText(parts_html(self.parts(key)))
            edge, ground = (self.accent, look.PANEL) if at == self.at else ("transparent", "transparent")
            row.setStyleSheet(f"background:{ground}; border-left:2px solid {edge};")

    def step(self, by: int) -> None:
        """↑↓: the next account to pick, round the list, past the one signed in now."""
        at = self.at
        for _ in self.ids:
            at = (at + by) % len(self.ids)
            if not self.is_current(self.ids[at]):
                break
        self.at = at
        self.draw()

    def click(self, at: int) -> None:
        if not self.is_current(self.ids[at]):
            self.at = at
            self.draw()

    def double_click(self, at: int) -> None:
        if not self.is_current(self.ids[at]):
            self.at = at
            self.choose()

    def turn_place(self, step: int) -> None:
        """←/→: the next place for the picked account's page, its email's other organisations' too, kept for
        it at once (accounts.keep_opens_in), Esc or not; not kept (accounts.json unreadable, or held by
        another tabmancer past UI_TRIES), said under the note (this sign-in still opens there)."""
        if not self.places:
            return
        turned = accountwords.turn(self.place, self.email, self.ids[self.at], [place.id for place in self.places], step)
        self.not_kept.setVisible(not accounts.keep_opens_in(turned.email, turned.place, UI_TRIES))  # held: ~75 ms
        self.draw()

    def choose(self) -> None:
        """Enter: the picked account's sign-in asked for, once (the window opens it, on a thread)."""
        if self.answered:
            return
        self.answered = True
        key = self.ids[self.at]
        email = "" if key == ANOTHER else self.email.get(key, key)
        self.accept()
        self.chosen.emit(email, self.place.get(key, DEFAULT), list(self.places))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Up:
            self.step(-1)
        elif key == Qt.Key.Key_Down:
            self.step(1)
        elif key == Qt.Key.Key_Left:
            self.turn_place(-1)
        elif key == Qt.Key.Key_Right:
            self.turn_place(1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.choose()
        else:
            super().keyPressEvent(event)  # Esc: rejected, nothing signed in
