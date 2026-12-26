"""Tests for the Claude config-dir profiles ('claude_accounts') GUI in desktop/signin.py."""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLabel, QWidget

from tabmancer import accounts, accountwords, browsers
from tabmancer.accounts import Account, ClaudeProfile
from tabmancer.desktop import look, signin
from tabmancer.desktop.profile import PROFILE_COLORS, ProfileDialog, Swatches
from tabmancer.desktop.signin import AccountsDialog

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-accounts-profiles-tests"])


@pytest.fixture
def cfg_dir(tmp_path, monkeypatch) -> Path:
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(cfg))
    return cfg


def _sample_seen() -> signin.Seen:
    current = Account("claude", "personal@example.com", "Max 5x", "u1", "o1", "", "claude_max")
    other = Account("claude", "work@example.com", "Team", "u2", "o2", "Acme Corp", "claude_team")
    places = [
        browsers.Place(browsers.DEFAULT, "default browser"),
        browsers.Place("chrome:Default", "Chrome · Personal", ("chrome",)),
    ]
    return signin.Seen(current, [(current, ""), (other, "2026-12-10T09:00:00")], places, {}, {})


def test_profile_dialog_validation_browse_swatches_and_allowed_folders(qapp, tmp_path, monkeypatch) -> None:
    holder = QWidget()
    existing_dir = tmp_path / "claude-existing"
    existing_dir.mkdir()
    existing = [ClaudeProfile(name="Existing", dir=existing_dir, color="#3B82F6")]

    dlg = ProfileDialog(holder, look.ACCENT, existing=existing)
    dlg.show()
    qapp.processEvents()

    # Required name
    dlg.name_input.setText("   ")
    dlg.save_btn.click()
    assert "Still needed: a name and a folder." == dlg.now.text() and dlg.name_input.hasFocus()
    assert dlg.result_profile is None and dlg.isVisible()

    # Required dir
    dlg.name_input.setText("Work")
    dlg.dir_input.setText("  ")
    dlg.save_btn.click()
    assert dlg.now.text() == "Still needed: a folder." and dlg.dir_input.hasFocus()

    # Invalid color hex
    work_dir = tmp_path / "claude-work"
    work_dir.mkdir()
    dlg.dir_input.setText(str(work_dir))
    dlg.color_input.setText("not-a-hex")
    QTest.keyClick(dlg.name_input, Qt.Key.Key_Return)
    assert "hex" in dlg.hue.about.text() and look.RED in dlg.hue.about.styleSheet() and dlg.color_input.hasFocus()

    # Duplicate folder check
    dlg.color_input.setText("#8B5CF6")
    dlg.dir_input.setText(str(existing_dir))
    dlg.save_btn.click()
    assert dlg.where.about.text() == "Existing has this folder already." and dlg.isVisible()

    # Browse button populates dir_input via QFileDialog
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **kw: str(work_dir))
    dlg.browse_btn.click()
    assert dlg.dir_input.text() == str(work_dir)

    # Swatch selection updates color_input, by a click and by the keys
    assert dlg.swatches.at() == 0
    QTest.mouseClick(dlg.swatches, Qt.MouseButton.LeftButton, pos=QPoint(2 * Swatches.WIDE + 9, 12))
    assert dlg.color_input.text() == PROFILE_COLORS[2]
    QTest.keyClick(dlg.swatches, Qt.Key.Key_Left)
    assert dlg.color_input.text() == PROFILE_COLORS[1] and dlg.shown.colour == PROFILE_COLORS[1]

    # Allowed folders parses newline and comma-separated paths cleanly
    dlg.allowed_input.setPlainText("C:/repos/alpha, C:/repos/beta\nC:/repos/alpha\nC:/repos/gamma")
    assert dlg.now.text() == "Adds Work, for 3 folders."
    QTest.keyClick(dlg.allowed_input, Qt.Key.Key_Return)  # a line more there: not Add
    assert dlg.isVisible()
    dlg.save_btn.click()
    assert dlg.result() == QDialog.DialogCode.Accepted
    assert dlg.result_profile == ClaudeProfile(
        name="Work",
        dir=work_dir,
        color=PROFILE_COLORS[1],
        allowed_folders=("C:/repos/alpha", "C:/repos/beta", "C:/repos/gamma"),
    )

    # No colour of its own is one too
    bare = ProfileDialog(holder, look.ACCENT, profile=ClaudeProfile(name="Bare", dir=work_dir), existing=existing)
    assert bare.now.text() == "Saves Bare, for any project." and bare.shown.colour and bare.color_input.text() == ""
    bare.reject()

    # Editing an existing profile permits keeping its own directory
    edit_dlg = ProfileDialog(holder, look.ACCENT, profile=existing[0], existing=existing)
    edit_dlg.name_input.setText("Existing Renamed")
    edit_dlg.save_btn.click()
    assert edit_dlg.result() == QDialog.DialogCode.Accepted
    assert edit_dlg.result_profile is not None and edit_dlg.result_profile.name == "Existing Renamed"

    dlg.deleteLater()
    edit_dlg.deleteLater()
    holder.deleteLater()
    qapp.processEvents()


def asked_profile(qapp, dlg) -> ProfileDialog:
    qapp.processEvents()
    (asked,) = [d for d in dlg.findChildren(ProfileDialog) if d.isVisible()]
    return asked


def kept(dlg) -> list[list[str]]:
    return [[cell.words for cell in line.cells[1:]] for line in dlg.kept.lines()]


def test_what_to_do_after_adding_is_said_and_only_a_browser_has_a_profile(qapp, cfg_dir, tmp_path, monkeypatch) -> None:
    usual, work = tmp_path / ".claude", tmp_path / ".claude-work"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(usual))
    holder = QWidget()
    dlg = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg.show()
    qapp.processEvents()
    after = (dlg.folder_now, dlg.folder_line, dlg.there_btn)
    assert dlg.none_kept.text() == accountwords.TWO_WHY and not any(part.isVisibleTo(dlg) for part in after)
    assert "browsers' profile names" in dlg.kept_words.text() and "keeps only the emails" in dlg.kept_words.text()

    dlg.save_profiles([ClaudeProfile("Work", work)])
    assert "Nobody is signed in to Work yet" in dlg.folder_now.text() and str(work) in dlg.folder_line.text()
    assert all(part.isVisibleTo(dlg) for part in after)

    work.mkdir()
    (work / ".claude.json").write_text('{"oauthAccount": {"emailAddress": "b@example.com"}}', encoding="utf-8")
    dlg.save_profiles([ClaudeProfile("Usual", usual), ClaudeProfile("Work", work)])
    dlg.kept.go_to("1")
    assert dlg.folder_now.text().startswith("Work is signed in as b@example.com.")
    dlg.kept.go_to("0")
    assert dlg.folder_now.text() == accountwords.usual_words("Usual")
    assert not dlg.folder_line.isVisibleTo(dlg) and not dlg.there_btn.isVisibleTo(dlg)  # the card above switches it
    dlg.sign_in_folder()
    assert dlg.isVisible()

    form = ProfileDialog(holder, look.ACCENT)
    for shown in (dlg, form):
        said = [label.text().replace(str(tmp_path), "") for label in shown.findChildren(QLabel)]  # its name is not ours
        assert [text for text in said if "profile" in text.casefold()] == ([dlg.kept_words.text()] if shown is dlg else [])
    form.reject()
    dlg.close()
    holder.deleteLater()
    qapp.processEvents()


def test_s_signs_in_to_the_picked_folder_and_leaves_the_usual_one(qapp, cfg_dir, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / ".claude"))
    monkeypatch.setattr(browsers, "launcher", lambda: tmp_path / "opens")
    work = ClaudeProfile("Work", tmp_path / ".claude-work")
    accounts.save_claude_profiles([work])
    holder = QWidget()
    seen, tabs, said = _sample_seen(), [], []
    monkeypatch.setattr(signin, "open_tabs", lambda launches: tabs.extend(launches) or [])
    monkeypatch.setattr(signin.claudeupdate, "before_opening", lambda tell: None)
    signing = signin.Accounts(holder)
    signing.said.connect(lambda words, *_: said.append(words))

    def press(places: dict) -> None:
        seen.picked = places
        dlg = AccountsDialog(holder, seen, 0, look.ACCENT)
        dlg.folder_chosen.connect(signing.sign_in)
        dlg.show()
        dlg.activateWindow()
        QTest.qWaitForWindowActive(dlg, 3000)
        QTest.keyClick(dlg.rows, Qt.Key.Key_S)
        dlg.sign_in_folder()  # a second press does nothing
        assert dlg.result() == QDialog.DialogCode.Accepted
        signing.settle()
        qapp.processEvents()

    # nobody there yet: any account, its page where another account's opens; the folder is made
    press({accounts.ANY_OTHER: "chrome:Default"})
    (tab,) = tabs
    env = dict(tab.env)
    assert tab.options == ("auth", "login") and env["CLAUDE_CONFIG_DIR"] == str(work.dir) and work.dir.is_dir()
    assert env[browsers.PLACE] == "chrome:Default"
    assert said == ["Signing in to Work in a new tab: finish it in Chrome · Personal. The top bar says when it is done."]

    # signed in there before: for that account, with nothing picked for it in your own browser
    (work.dir / ".claude.json").write_text('{"oauthAccount": {"emailAddress": "b@example.com"}}', encoding="utf-8")
    press({})
    assert tabs[1].options == ("auth", "login", "--email", "b@example.com")
    assert tabs[1].env == (("CLAUDE_CONFIG_DIR", str(work.dir)),) and "finish it in your browser." in said[1]

    holder.deleteLater()
    qapp.processEvents()


def test_accounts_dialog_add_edit_remove_profiles_and_preserves_keyboard_nav(qapp, cfg_dir, tmp_path) -> None:
    holder = QWidget()
    dlg = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg.show()
    qapp.processEvents()

    changed_events: list[bool] = []
    dlg.profiles_changed.connect(lambda: changed_events.append(True))

    # Initially empty: nothing to edit or remove, and their keys do nothing
    assert dlg.profiles == [] and dlg.none_kept.isVisibleTo(dlg)
    assert not dlg.edit_btn.isVisibleTo(dlg) and not dlg.remove_btn.isVisibleTo(dlg)
    dlg.edit_profile()
    dlg.remove_btn.click()
    assert not dlg.findChildren(ProfileDialog) and not changed_events

    work_dir = tmp_path / "claude-work"
    personal_dir = tmp_path / "claude-personal"
    work_dir.mkdir()
    personal_dir.mkdir()

    # 1) Add profile via "Add"; left with Esc, nothing is added
    dlg.add_btn.click()
    asked_profile(qapp, dlg).reject()
    assert dlg.profiles == [] and not changed_events
    dlg.add_btn.click()
    form = asked_profile(qapp, dlg)
    form.name_input.setText("Work")
    form.dir_input.setText(str(work_dir))
    form.color_input.setText("#F97316")
    form.allowed_input.setPlainText("C:/repos/acme")
    form.save()
    qapp.processEvents()

    assert len(changed_events) == 1
    assert kept(dlg) == [["Work", str(work_dir), "C:/repos/acme"]] and dlg.kept.lines()[0].cells[0].ink == "#F97316"
    assert not dlg.none_kept.isVisibleTo(dlg) and dlg.edit_btn.isVisibleTo(dlg)
    saved = accounts.claude_profiles()
    assert len(saved) == 1 and saved[0].name == "Work" and saved[0].color == "#F97316"

    # 2) Edit profile via Enter on its row (and the Edit button)
    QTest.keyClick(dlg.kept, Qt.Key.Key_Return)
    asked_profile(qapp, dlg).reject()
    dlg.edit_btn.click()
    form = asked_profile(qapp, dlg)
    assert form.name_input.text() == "Work"
    form.name_input.setText("Work Team")
    form.dir_input.setText(str(personal_dir))
    form.color_input.setText("#10B981")
    form.allowed_input.setPlainText("")
    form.save()
    qapp.processEvents()

    assert len(changed_events) == 2 and dlg.isVisible()
    saved = accounts.claude_profiles()
    assert len(saved) == 1
    assert saved[0].name == "Work Team" and saved[0].dir == personal_dir and saved[0].color == "#10B981"
    assert saved[0].allowed_folders == () and kept(dlg)[0][2] == "any project"

    # Keyboard navigation for sign-in accounts still works cleanly with profile buttons present
    keys = [line.key for line in dlg.rows.lines()]
    assert dlg.rows.at == keys[1]
    QTest.keyClick(dlg.rows, Qt.Key.Key_Down)
    assert dlg.rows.at == keys[2]
    QTest.keyClick(dlg.rows, Qt.Key.Key_Up)
    assert dlg.rows.at == keys[1]

    # 3) Remove profile: asked first, taken back by another account picked, done by the second press, undone by Ctrl+Z
    dlg.remove_btn.click()
    assert dlg.remove_btn.text() == "Really remove Work Team?" and "sessions stay" in dlg.now.text()
    QTest.keyClick(dlg.rows, Qt.Key.Key_Down)
    assert dlg.remove_btn.text() == "Remove" and "sign-in" in dlg.now.text() and len(changed_events) == 2
    assert not any(one.autoRepeat() for one in dlg.findChildren(QShortcut))  # a key held is one press
    dlg.activateWindow()
    QTest.qWaitForWindowActive(dlg, 3000)
    for _ in range(2):
        QTest.keyClick(dlg.rows, Qt.Key.Key_R)  # its key, from the accounts too
    qapp.processEvents()

    assert len(changed_events) == 3 and "Ctrl+Z" in dlg.now.text()
    assert dlg.profiles == [] and dlg.none_kept.isVisibleTo(dlg)
    assert accounts.claude_profiles() == []
    QTest.keyClick(dlg.rows, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert accounts.claude_profiles() == saved and len(changed_events) == 4
    dlg.undo()  # once
    assert accounts.claude_profiles() == saved and len(changed_events) == 4

    for key in (Qt.Key.Key_E, Qt.Key.Key_Plus):
        QTest.keyClick(dlg.rows, key)
        asked_profile(qapp, dlg).reject()
        qapp.processEvents()
        dlg.activateWindow()
        QTest.qWaitForWindowActive(dlg, 3000)

    # Esc still closes dialog cleanly without signing in
    left: list[int] = []
    dlg.finished.connect(left.append)
    QTest.keyClick(dlg.rows, Qt.Key.Key_Escape)
    assert left == [QDialog.DialogCode.Rejected]

    # Clickable Sign in and Close buttons work without stealing key focus from AccountsDialog
    dlg2 = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg2.show()
    qapp.processEvents()
    chosen: list = []
    dlg2.chosen.connect(lambda *picked: chosen.append(picked))
    assert dlg2.sign_in_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert dlg2.close_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    dlg2.sign_in_btn.click()
    assert len(chosen) == 1 and dlg2.result() == QDialog.DialogCode.Accepted

    dlg3 = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg3.show()
    qapp.processEvents()
    dlg3.close_btn.click()
    assert dlg3.result() == QDialog.DialogCode.Rejected

    lbl = signin.AccountsLabel()
    assert ":hover" in lbl.styleSheet()
    lbl.deleteLater()

    # 4) Many profiles scroll in their list so Sign in / Close remain in bounds
    many_profiles = [
        ClaudeProfile(name=f"Profile {i}", dir=str(tmp_path / f"prof-{i}"))
        for i in range(8)
    ]
    accounts.save_claude_profiles(many_profiles)
    dlg_many = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg_many.show()
    qapp.processEvents()
    assert len(dlg_many.kept.lines()) == 8 and dlg_many.kept.verticalScrollBar().maximum() > 0
    assert dlg_many.kept.height() <= 220
    assert dlg_many.rect().contains(dlg_many.sign_in_btn.geometry())
    assert dlg_many.rect().contains(dlg_many.close_btn.geometry())
    dlg_many.close()

    holder.deleteLater()
    qapp.processEvents()
