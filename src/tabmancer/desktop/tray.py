"""The dashboard window's place in the system tray (Sinan's choice, 2026-11-23): closing the window puts it there,
and tabmancer goes on (it reads the sessions, acts and sends its desktop notes) till you quit, with q in the
window or Quit in the icon's menu. Only where the desktop has a tray (available): elsewhere closing the window
quits, as before. Bit's on, calm and away join the menu with the pet."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from . import icon, taskbar

TIP = "tabmancer"
OPEN = "Open tabmancer"
QUIT = "Quit tabmancer"
KEPT_TITLE = "tabmancer is still running"
KEPT = "It keeps watching your sessions from here. To quit, pick Quit in this icon's menu, or press q in the window."
KEPT_MS = 6000
NEWER = "Click here to update. Your terminals stay open."
NOTE_MS = 12000
CLICKS = (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick)


def available() -> bool:
    """Whether this desktop has a system tray (some Linux desktops have none)."""
    return QSystemTrayIcon.isSystemTrayAvailable()


class Tray(QObject):
    """Bit's icon in the tray and its menu. opened: Open picked, or the icon clicked; quit: Quit picked."""

    opened = Signal()
    quit = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.told = False  # where the window went, said once a run
        self.count = 0  # how many need you, as it shows it
        self.then: Callable[[], None] | None = None  # what a click on the note shown last does: Qt says no more than 'clicked'
        self.menu = QMenu(parent)
        opening = QAction(OPEN, self.menu)
        opening.triggered.connect(self.open_picked)
        self.menu.addAction(opening)
        self.menu.setDefaultAction(opening)
        self.menu.addSeparator()
        quitting = QAction(QUIT, self.menu)
        quitting.triggered.connect(self.quit_picked)
        self.menu.addAction(quitting)
        self.icon = QSystemTrayIcon(icon.app_icon(), self)  # Bit's head, drawn for each size
        self.icon.setToolTip(TIP)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.clicked)
        self.icon.messageClicked.connect(self.note_clicked)
        self.icon.show()

    def tell(self, count: int) -> None:
        """How many need you: on Bit's head, and in what the mouse on it says."""
        if count == self.count:
            return
        self.count = count
        self.icon.setIcon(icon.app_icon(count))
        self.icon.setToolTip(f"{TIP}: {taskbar.words(count)}" if count else TIP)

    def open_picked(self) -> None:
        self.opened.emit()

    def quit_picked(self) -> None:
        self.quit.emit()

    def clicked(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """A click on the icon brings the window back; the right button opens the menu (Qt does that)."""
        if reason in CLICKS:
            self.opened.emit()

    def tell_kept(self) -> None:
        """The window went to the tray: said the first time in a run, with how to quit."""
        if self.told:
            return
        self.told, self.then = True, None
        self.icon.showMessage(KEPT_TITLE, KEPT, QSystemTrayIcon.MessageIcon.Information, KEPT_MS)

    def note(self, title: str, words: str, then: Callable[[], None]) -> None:
        """A note of the desktop's own, in tabmancer's name; then: what a click on it does."""
        self.then = then
        self.icon.showMessage(title, words, self.icon.icon(), NOTE_MS)

    def note_clicked(self) -> None:
        then, self.then = self.then, None
        if then is not None:
            then()

    def remove(self) -> None:
        """tabmancer quits: the icon goes at once, not when the process ends."""
        self.icon.hide()
