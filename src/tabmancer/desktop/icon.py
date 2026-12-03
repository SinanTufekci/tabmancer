"""tabmancer's icon (Sinan's pick, 2026-11-30): Bit's head, drawn pixel by pixel for each size it is shown at,
hard edges, never scaled: the white helmet with a dark rim (it holds on a light tray as on a dark one), the grey
antenna with the orange beacon on top, the dark visor and its two eyes. One QIcon holds every size, for the tray
and every window (use() sets it as the application's icon when a window runs). Its pixels are bithead's, as the
desktop shortcut's .ico has them.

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

from .. import bithead

APP_ID = bithead.APP_ID  # the taskbar's name for the app; the desktop shortcut carries it too (shortcuts)

# The tray at 100, 125, 150 and 200 %, title bars, taskbar, Alt+Tab: each drawn for itself.
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 64, 128)
RIM, ANTENNA, PAINTS, SIDES = bithead.RIM, bithead.ANTENNA, bithead.PAINTS, bithead.SIDES


def head(size: int) -> QImage:
    """Bit's head drawn for this size, size x size pixels, clear round it (bithead.pixels: the .ico's too)."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    ink = {name: QColor(*rgb).rgba() for name, rgb in PAINTS.items()}
    for (x, y), paint in bithead.pixels(size).items():
        image.setPixel(x, y, ink[paint])
    return image


@functools.cache
def app_icon() -> QIcon:
    """Every size of Bit's head in one icon: the tray's and the windows' (needs the application made)."""
    made = QIcon()
    for size in SIZES:
        made.addPixmap(QPixmap.fromImage(head(size)))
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
    desktop shortcut's .ico already exists in the config folder, refresh it in place when the icon changes."""
    set_app_id()
    if sys.platform == "win32" and bithead.ico_path().is_file():
        try:
            bithead.write_ico()
        except OSError:
            pass
    app.setWindowIcon(app_icon())
