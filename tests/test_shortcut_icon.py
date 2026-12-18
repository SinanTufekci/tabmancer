"""The desktop shortcut is tabmancer's (shortcuts.py): Bit's head as its icon (bithead's .ico, never claude.exe's),
words for every CLI, and on the window's one the window's taskbar ID, so pinned it and the open window are one
button. On Windows a real shortcut is written and read back, in the test's own folder (TABMANCER_SHORTCUT_DIR),
never on the desktop."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tabmancer import bithead, cli, desktop, shortcuts

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="shortcuts and their properties are Windows'")
TARGET = r"C:\Windows\System32\notepad.exe"  # there on every Windows; never started here


def icon_and_words(path: Path) -> tuple[str, str]:
    out = shortcuts._powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_PATH);"
                                "$s.IconLocation; $s.Description", path=str(path))
    icon, _, words = out.partition("\n")
    return icon.strip(), words.strip()


def shell_app_id(path: Path) -> str:
    """The shortcut's System.AppUserModel.ID as Explorer reads it (not through shortcuts' own reading)."""
    return shortcuts._powershell("(New-Object -ComObject Shell.Application).Namespace($env:SC_FOLDER)"
                                 ".ParseName($env:SC_NAME).ExtendedProperty('System.AppUserModel.ID')",
                                 folder=str(path.parent), name=path.name)


@on_windows
def test_the_windows_shortcut_shows_bits_head_says_every_cli_and_carries_the_windows_taskbar_id(
        tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_SHORTCUT_DIR", str(tmp_path / "desktop"))
    (tmp_path / "desktop").mkdir()
    monkeypatch.setattr(shortcuts, "window_argv", lambda: [TARGET])
    path = shortcuts.window_shortcut()
    assert path == tmp_path / "desktop" / "tabmancer.lnk" and path.is_file()
    assert shortcuts.read_shortcut(path) == (TARGET, "")
    assert icon_and_words(path) == (f"{bithead.ico_path()},0", shortcuts.ABOUT)
    assert bithead.ico_path().read_bytes() == bithead.ico()
    assert all(name in shortcuts.ABOUT for name in ("Claude Code", "Antigravity", "Codex"))
    assert shortcuts.link_app_id(path) == bithead.APP_ID == shell_app_id(path)
    again = shortcuts.window_shortcut()  # made again over it: the same, still one button with the window
    assert again == path and shortcuts.link_app_id(path) == bithead.APP_ID


@on_windows
def test_another_shortcut_has_the_head_but_not_the_windows_taskbar_id(tmp_path):
    path = shortcuts.write_shortcut(tmp_path, "work (Claude)", [TARGET, "open", "work"], shortcuts.ABOUT)
    assert shortcuts.read_shortcut(path) == (TARGET, "open work")
    assert icon_and_words(path)[0] == f"{bithead.ico_path()},0"
    assert shortcuts.link_app_id(path) is None and shell_app_id(path) == ""  # a terminal tab's: its own button
    assert shortcuts.set_link_app_id(tmp_path / "none.lnk", bithead.APP_ID) is False  # no shortcut there


def test_with_no_ico_to_write_the_shortcut_keeps_windows_own_icon(monkeypatch):
    def refused():
        raise PermissionError("read-only")

    with monkeypatch.context() as scoped:
        scoped.setattr(bithead, "write_ico", refused)
        assert shortcuts._icon() == ""
    assert shortcuts._icon() == str(bithead.ico_path())


def test_off_windows_no_property_is_touched(monkeypatch, tmp_path):
    path = tmp_path / "tabmancer.lnk"
    path.write_bytes(b"")
    monkeypatch.setattr(shortcuts.sys, "platform", "linux")
    assert shortcuts.set_link_app_id(path, bithead.APP_ID) is False and shortcuts.link_app_id(path) is None


def test_tabmancer_shortcut_writes_the_windows_one_with_its_words_and_taskbar_id(monkeypatch, tmp_path):
    """The command, as the window's Settings menu: shortcuts.window_shortcut (the shortcut itself is written by
    the stand-in here: the real one is above)."""
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setenv("TABMANCER_SHORTCUT_DIR", str(tmp_path))
    monkeypatch.setattr(desktop, "available", lambda: True)
    monkeypatch.setattr(shortcuts, "window_argv", lambda: ["C:/bin/tabmancer-desktop.exe"])
    written, marked = [], []
    monkeypatch.setattr(shortcuts, "write_shortcut", lambda folder, name, argv, about:
                        written.append((folder, name, argv, about)) or folder / f"{name}.lnk")
    monkeypatch.setattr(shortcuts, "set_link_app_id", lambda path, app_id: marked.append((path, app_id)) or True)
    cli.create_shortcut()
    assert written == [(tmp_path, "tabmancer", ["C:/bin/tabmancer-desktop.exe"], shortcuts.ABOUT)]
    assert marked == [(tmp_path / "tabmancer.lnk", bithead.APP_ID)]
    monkeypatch.setattr(desktop, "available", lambda: False)  # the terminal dashboard's: its own button
    monkeypatch.setattr(cli, "has_textual", lambda: True)
    monkeypatch.setattr(shortcuts, "picker_argv", lambda extra, title=shortcuts.PICKER_TITLE: ["wt", *extra])
    cli.create_shortcut()
    assert written[-1] == (tmp_path, "tabmancer", ["wt", shortcuts.TERMINAL], shortcuts.ABOUT) and len(marked) == 1
