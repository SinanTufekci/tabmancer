"""How many need you, on tabmancer's button in the taskbar and in the tray (desktop/taskbar.py, tray.Tray.tell): the red
sign laid over the button where Windows takes it, else drawn on the window's own icon.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import sys

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.desktop import icon, taskbar, tray


@pytest.fixture
def window():
    QApplication.instance() or QApplication(["tabmancer-tests"])
    made = QWidget()
    yield made
    made.deleteLater()


@pytest.mark.parametrize("takes", [True, False])
def test_the_sign_is_over_the_button_or_on_the_windows_icon_never_both(window, monkeypatch, takes):
    laid = []
    monkeypatch.setattr(taskbar, "lay", lambda _window, count: laid.append(count) or takes)
    sign = taskbar.Sign()
    sign.tell(window, 0)
    assert laid == [] and window.windowIcon().cacheKey() != icon.app_icon(1).cacheKey()  # nobody ever did: nothing to do
    sign.tell(window, 2)
    assert window.windowIcon().cacheKey() == icon.app_icon(2, sign=not takes).cacheKey()
    sign.tell(window, 2)
    assert laid == [2, 2]  # laid again at each reading: the button may be a new one
    sign.tell(window, 0)
    sign.tell(window, 0)
    assert laid == [2, 2, 0] and window.windowIcon().cacheKey() == icon.app_icon().cacheKey()
    sign.tell(window, 40)
    assert laid[-1] == icon.MOST


def test_the_taskbar_gets_the_sign_and_what_it_says_and_the_icon_is_let_go(window, monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows' taskbar")
    asked, gone = [], []
    monkeypatch.setattr(taskbar, "_overlay", lambda: lambda *call: asked.append(call) or 0)
    destroy = taskbar._destroy()
    monkeypatch.setattr(taskbar, "_destroy", lambda: lambda sign: gone.append(sign) or destroy(sign))
    assert taskbar.lay(window, 1) is False and asked == []  # hidden: it has no button
    window.show()
    assert taskbar.lay(window, 1) and taskbar.lay(window, 3) and taskbar.lay(window, 0)
    assert [words for _, _, words in asked] == ["1 needs you", "3 need you", ""]
    assert [sign for _, sign, _ in asked] == [*gone, 0] and all(gone)


def test_where_there_is_no_such_taskbar_it_is_not_laid(window, monkeypatch):
    monkeypatch.setattr(taskbar.sys, "platform", "linux")
    taskbar._overlay.cache_clear()
    window.show()
    try:
        assert taskbar.lay(window, 1) is False
    finally:
        taskbar._overlay.cache_clear()


def test_the_tray_says_how_many_need_you(window):
    shown = tray.Tray(window)
    shown.tell(3)
    assert shown.icon.icon().cacheKey() == icon.app_icon(3).cacheKey() and shown.icon.toolTip() == "tabmancer: 3 need you"
    shown.tell(0)
    assert shown.icon.icon().cacheKey() == icon.app_icon().cacheKey() and shown.icon.toolTip() == tray.TIP
    shown.remove()
