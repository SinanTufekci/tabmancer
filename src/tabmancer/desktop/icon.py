"""tabmancer's icon (Sinan's pick, 2026-12-26): Bit's head, made for each size it is shown at, never scaled (bithead: the
desktop shortcut's .ico has the same). One QIcon holds every size, for the tray and every window (use() sets it as the
application's icon when a window runs). While someone needs you Bit's beacon is red and its eyes are wide, and a red sign
says how many: in the tray (tray.Tray.tell), and on the taskbar's button (taskbar).

On Windows the taskbar groups windows by the program that runs them, and a window run by python(w).exe sits in
python's group under python's own plain icon, whatever icon the window has (measured on a real taskbar, with
Sinan's own window open): use() gives the process its own application ID, so tabmancer's windows get a button
of their own with Bit's head on it."""

from __future__ import annotations

import ctypes
import functools
import sys

from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import QApplication

from .. import appmenu, bithead

APP_ID = bithead.APP_ID  # the taskbar's name for the app; the desktop shortcut carries it too (shortcuts)

# The tray at 100, 125, 150 and 200 %, title bars, taskbar, Alt+Tab: each drawn for itself.
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 64, 128)
MOST = 10  # more than nine are one picture: 9+


def head(size: int, count: int = 0, sign: bool = True) -> QImage:
    """Bit's head for this size, size x size pixels, clear round it (bithead.rgba: the .ico's too). count: how many
    need you; sign: said on the red sign (else only its look tells)."""
    return QImage(b"".join(bithead.rgba(size, count, sign)), size, size, 4 * size, QImage.Format.Format_RGBA8888).copy()


def badge(size: int, count: int) -> QImage:
    """The red sign alone."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    for (x, y), paint in bithead.badge(size, count).items():
        image.setPixel(x, y, QColor(*bithead.PAINTS[paint]).rgba())
    return image


def app_icon(count: int = 0, sign: bool = True) -> QIcon:
    """Every size of Bit's head in one icon: the tray's and the windows' (needs the application made). count: how many
    need you; sign: with the red sign that says so."""
    return _icon(min(count, MOST) if sign else min(count, 1), sign or not count)


@functools.cache
def _icon(count: int, sign: bool) -> QIcon:
    made = QIcon()
    for size in SIZES:
        made.addPixmap(QPixmap.fromImage(head(size, count, sign)))
    return made


def set_app_id() -> bool:
    """Windows only: this process is tabmancer to the taskbar (APP_ID), before its first window shows, so its
    windows are not grouped under python's. False where there is no taskbar to tell, or it would not take it."""
    if sys.platform != "win32":
        return False
    try:
        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID) == 0  # S_OK
    except (AttributeError, OSError):
        return False


def use(app: QApplication) -> None:
    """Bit's head as the application's icon, on every window, and tabmancer's own button on the taskbar (run, of
    the dashboard and of the monitor, call it once the application is made, before a window is shown). If a
    desktop shortcut's .ico is in the config folder, refresh it in place when the icon changes."""
    set_app_id()
    app.setDesktopFileName(appmenu.ENTRY)  # Linux: the dock has the window under the menu's entry
    if sys.platform == "win32":
        try:
            bithead.refresh_icos()
        except OSError:
            pass
    app.setWindowIcon(app_icon())
