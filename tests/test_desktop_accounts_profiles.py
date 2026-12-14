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

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLabel, QPushButton, QWidget

from tabmancer import accounts, browsers
from tabmancer.accounts import Account, ClaudeProfile
from tabmancer.desktop import look, signin
from tabmancer.desktop.signin import AccountsDialog, ProfileDialog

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
    assert dlg.error_lbl.isVisibleTo(dlg) and "name" in dlg.error_lbl.text().lower()
    assert dlg.result_profile is None

    # Required dir
    dlg.name_input.setText("Work")
    dlg.dir_input.setText("  ")
    dlg.save_btn.click()
    assert dlg.error_lbl.isVisibleTo(dlg) and "folder" in dlg.error_lbl.text().lower()

    # Invalid color hex
    work_dir = tmp_path / "claude-work"
    work_dir.mkdir()
    dlg.dir_input.setText(str(work_dir))
    dlg.color_input.setText("not-a-hex")
    dlg.save_btn.click()
    assert dlg.error_lbl.isVisibleTo(dlg) and "hex" in dlg.error_lbl.text().lower()

    # Duplicate folder check
    dlg.color_input.setText("#8B5CF6")
    dlg.dir_input.setText(str(existing_dir))
    dlg.save_btn.click()
    assert dlg.error_lbl.isVisibleTo(dlg) and "already used" in dlg.error_lbl.text().lower()

    # Browse button populates dir_input via QFileDialog
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **kw: str(work_dir))
    dlg.browse_btn.click()
    assert dlg.dir_input.text() == str(work_dir)

    # Swatch selection updates color_input
    dlg.swatch_buttons[1].click()
    assert dlg.color_input.text() == signin.PROFILE_COLORS[1]

    # Allowed folders parses newline and comma-separated paths cleanly
    dlg.allowed_input.setPlainText("C:/repos/alpha, C:/repos/beta\nC:/repos/alpha\nC:/repos/gamma")
    dlg.save_btn.click()
    assert dlg.result() == QDialog.DialogCode.Accepted
    assert dlg.result_profile == ClaudeProfile(
        name="Work",
        dir=work_dir,
        color=signin.PROFILE_COLORS[1],
        allowed_folders=("C:/repos/alpha", "C:/repos/beta", "C:/repos/gamma"),
    )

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


def test_accounts_dialog_add_edit_remove_profiles_and_preserves_keyboard_nav(qapp, cfg_dir, tmp_path, monkeypatch) -> None:
    holder = QWidget()
    dlg = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg.show()
    qapp.processEvents()

    changed_events: list[bool] = []
    dlg.profiles_changed.connect(lambda: changed_events.append(True))

    # Initially empty
    assert dlg.profiles == []
    assert dlg.profile_rows == []
    assert dlg.profiles_empty.isVisibleTo(dlg)

    work_dir = tmp_path / "claude-work"
    personal_dir = tmp_path / "claude-personal"
    work_dir.mkdir()
    personal_dir.mkdir()

    # 1) Add profile via "+ Add profile" button
    def fake_add_exec(self: ProfileDialog) -> int:
        self.name_input.setText("Work")
        self.dir_input.setText(str(work_dir))
        self.color_input.setText("#F97316")
        self.allowed_input.setPlainText("C:/repos/acme")
        self._save()
        return self.result()

    monkeypatch.setattr(ProfileDialog, "exec", fake_add_exec)
    dlg.add_profile_btn.click()
    qapp.processEvents()

    assert len(changed_events) == 1
    assert len(dlg.profiles) == 1
    assert len(dlg.profile_rows) == 1
    assert not dlg.profiles_empty.isVisibleTo(dlg)
    row_labels = " ".join(lbl.text() for lbl in dlg.profile_rows[0].findChildren(QLabel))
    assert "Work" in row_labels and str(work_dir) in row_labels and "acme" in row_labels
    saved = accounts.claude_profiles()
    assert len(saved) == 1 and saved[0].name == "Work" and saved[0].color == "#F97316"

    # 2) Edit profile via row Edit button
    def fake_edit_exec(self: ProfileDialog) -> int:
        assert self.name_input.text() == "Work"
        self.name_input.setText("Work Team")
        self.dir_input.setText(str(personal_dir))
        self.color_input.setText("#10B981")
        self.allowed_input.setPlainText("")
        self._save()
        return self.result()

    monkeypatch.setattr(ProfileDialog, "exec", fake_edit_exec)
    edit_btn = next(b for b in dlg.profile_rows[0].findChildren(QPushButton) if b.text() == "Edit")
    edit_btn.click()
    qapp.processEvents()

    assert len(changed_events) == 2
    saved = accounts.claude_profiles()
    assert len(saved) == 1
    assert saved[0].name == "Work Team" and saved[0].dir == personal_dir and saved[0].color == "#10B981"
    assert saved[0].allowed_folders == ()

    # Keyboard navigation for sign-in accounts still works cleanly with profile buttons present
    assert dlg.at == 1
    QTest.keyClick(dlg, Qt.Key.Key_Down)
    assert dlg.at == 2
    QTest.keyClick(dlg, Qt.Key.Key_Up)
    assert dlg.at == 1

    # 3) Remove profile via row Remove button
    rem_btn = next(b for b in dlg.profile_rows[0].findChildren(QPushButton) if b.text() == "Remove")
    rem_btn.click()
    qapp.processEvents()

    assert len(changed_events) == 3
    assert dlg.profiles == []
    assert dlg.profile_rows == []
    assert dlg.profiles_empty.isVisibleTo(dlg)
    assert accounts.claude_profiles() == []

    # Esc still closes dialog cleanly without signing in
    QTest.keyClick(dlg, Qt.Key.Key_Escape)
    assert dlg.result() == QDialog.DialogCode.Rejected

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

    # 4) Many profiles stay bounded in a scroll area so Sign in / Close remain in bounds
    many_profiles = [
        ClaudeProfile(name=f"Profile {i}", dir=str(tmp_path / f"prof-{i}"))
        for i in range(8)
    ]
    accounts.save_claude_profiles(many_profiles)
    dlg_many = AccountsDialog(holder, _sample_seen(), 0, look.ACCENT)
    dlg_many.show()
    qapp.processEvents()
    assert dlg_many.profiles_scroll.isVisible()
    assert dlg_many.profiles_scroll.height() <= 220
    assert dlg_many.rect().contains(dlg_many.sign_in_btn.geometry())
    assert dlg_many.rect().contains(dlg_many.close_btn.geometry())
    dlg_many.close()
    dlg_many.deleteLater()

    holder.deleteLater()
    qapp.processEvents()
