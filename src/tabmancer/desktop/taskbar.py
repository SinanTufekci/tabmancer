"""The red sign on tabmancer's button in Windows' taskbar: how many need you. The button shows the window's icon, but a
pinned one its shortcut's, whatever the window has: so Windows is asked to lay the sign over either (ITaskbarList3). Off
Windows, and where it will not, the sign is on the window's own icon instead (show)."""

from __future__ import annotations

import ctypes
import functools
import sys
from collections.abc import Callable

from PySide6.QtWidgets import QWidget

from ..shortcuts import _Guid
from . import icon

TASKBAR_LIST, TASKBAR_LIST_3 = "56FDF344-FD6D-11D0-958A-006097C9A090", "EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF"
START, OVERLAY = 3, 18  # ITaskbarList3's methods, by their place in its table: HrInit, SetOverlayIcon
SMALL_ICON = 49  # SM_CXSMICON: how large an icon laid over another is


@functools.cache
def _overlay() -> Callable[[int, int, str], int] | None:
    """SetOverlayIcon(window, icon, words), made once (a ctypes type for each call would never be freed); None where
    there is no such taskbar. For the window's own thread, which Qt has made ready for COM."""
    if sys.platform != "win32":
        return None
    try:
        bar = ctypes.c_void_p()
        ctypes.OleDLL("ole32").CoCreateInstance(ctypes.byref(_Guid.of(TASKBAR_LIST)), None, 1,
                                                ctypes.byref(_Guid.of(TASKBAR_LIST_3)), ctypes.byref(bar))
        table = ctypes.cast(bar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        if ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(table[START])(bar) != 0:
            return None
        call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p)(table[OVERLAY])
    except (AttributeError, OSError):
        return None
    return lambda window, sign, words: call(bar, window, sign, words)


def words(count: int) -> str:
    return "" if not count else f"{count} needs you" if count == 1 else f"{count} need you"


def lay(window: QWidget, count: int) -> bool:
    """The sign over the window's button, or none for 0. False where Windows does not take it."""
    call = _overlay()
    if call is None or not window.isVisible():
        return False
    sign = 0
    if count:
        size = ctypes.windll.user32.GetSystemMetrics(SMALL_ICON) or 16
        sign = icon.badge(size, count).toHICON()
    try:
        return call(int(window.winId()), sign, words(count)) == 0
    except OSError:
        return False
    finally:
        if sign:  # the taskbar has a copy
            _destroy()(sign)


@functools.cache
def _destroy() -> Callable[[int], int]:
    call = ctypes.WinDLL("user32").DestroyIcon
    call.argtypes = [ctypes.c_void_p]
    return call


class Sign:
    """What the window's button and icon say now; told at every reading, for a button is made anew when the window comes
    back from the tray, and has lost its sign then."""

    def __init__(self) -> None:
        self.shown: tuple[int, bool] | None = None  # how many, and whether the taskbar has the sign

    def tell(self, window: QWidget, count: int) -> None:
        count = min(count, icon.MOST)
        if not count and self.shown in (None, (0, True), (0, False)):
            return
        laid = lay(window, count)
        if self.shown != (count, laid):
            window.setWindowIcon(icon.app_icon(count, sign=not laid))
            self.shown = count, laid
