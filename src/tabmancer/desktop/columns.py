"""The classic window's columns keep their widths when the window is made narrower and wide again. Qt takes from
every column when the window shrinks, and gives all of what comes back to the panels on the right: the list stayed
narrow (880 px, then 555, in a window of 1660 made 1130 wide for a moment)."""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QDockWidget, QMainWindow

Widths = dict[QDockWidget, int]


class Columns(QObject):
    """As wide as you had them (yours: the window's width, each panel's), and as Qt made them in the narrowest
    window since (least). Between the two each panel goes evenly from one to the other. At your width again the
    panels are as you had them, once, and those on the right have the rest; past that the room is Qt's to give:
    in a very wide window the list grows too, and held to your width it went back and forth at every step."""

    def __init__(self, window: QMainWindow, docks: list[QDockWidget]) -> None:
        super().__init__(window)
        self.docks = docks
        self.yours: tuple[int, Widths] | None = None
        self.least: tuple[int, Widths] | None = None
        self.placed: dict[QDockWidget, Qt.DockWidgetArea] = {}  # the panels yours was taken with
        self.wide = 0  # the window's width at the last resize
        self.soon = QTimer(self, singleShot=True, interval=0)  # once Qt has laid them out
        self.soon.timeout.connect(self.take)
        window.installEventFilter(self)
        for dock in docks:
            dock.visibilityChanged.connect(self.moved)
            dock.topLevelChanged.connect(self.moved)
            dock.dockLocationChanged.connect(self.moved)

    def window(self) -> QMainWindow:
        """Asked of Qt, never kept: a reference to it here would keep a closed window from going."""
        return cast(QMainWindow, self.parent())

    def shown(self) -> dict[QDockWidget, Qt.DockWidgetArea]:
        return {dock: self.window().dockWidgetArea(dock) for dock in self.docks
                if dock.isVisible() and not dock.isFloating()}

    def widths(self) -> Widths:
        return {dock: dock.width() for dock in self.shown()}

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease:  # the window's own: the line between two panels let go
            self.soon.start()
        return False

    def moved(self, *_) -> None:
        """A panel shown, closed, floated or put elsewhere; not the whole window minimised and back."""
        shown = self.shown()
        if shown and shown != self.placed:
            self.soon.start()

    def take(self) -> None:
        """The widths as they are now are yours."""
        self.placed = self.shown()
        self.yours, self.least = (self.window().width(), self.widths()) if self.placed else None, None

    def resized(self) -> None:
        """The window has another width: Qt has laid the panels out in it already."""
        shown, wide = self.shown(), self.window().width()
        narrower, self.wide = wide < self.wide, wide
        if not shown:
            return  # the canvas window: no panels
        if self.yours is None or shown != self.placed:
            self.take()
            return
        full, yours = self.yours
        if wide >= full:
            right, now = Qt.DockWidgetArea.RightDockWidgetArea, self.widths()
            taken = narrower and any(now[dock] < width for dock, width in yours.items())
            if self.least is None and not taken:
                return
            self.least = None
            want = {dock: width + (wide - full if shown[dock] == right else 0) for dock, width in yours.items()}
        elif self.least is None or wide <= self.least[0]:
            self.least = (wide, self.widths())
            return
        else:
            narrow, least = self.least
            part = (wide - narrow) / (full - narrow)
            want = {dock: round(least[dock] + (width - least[dock]) * part) for dock, width in yours.items()}
        if want != self.widths():
            self.window().resizeDocks(list(want), list(want.values()), Qt.Orientation.Horizontal)
