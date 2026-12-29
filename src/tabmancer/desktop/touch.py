"""That somebody is at the window: a key, a click, the wheel or the mouse moved in it or in one of its dialogs. Only that:
which key, or where, is neither kept nor told.

A filter over the whole application would run for every paint and timer; this one sits on the window system's side of each
window (its QWindow), where only its own input arrives, and is off for a minute after each touch it told."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QPointF, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtWidgets import QApplication, QWidget

REST_MS = 60_000  # after a touch was told
FAR = 3  # pixels: Windows tells of the mouse, unmoved, when something changes under it
PRESSES = frozenset((QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel, QEvent.Type.TouchBegin))


class Touch(QObject):
    """Its parent the window it watches."""

    touched = Signal()

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.windows: list[QWindow] = []  # with the filter on
        self.close_look = False
        self.pressed = 0.0  # the last key or click, by the monotonic clock; known in a close look only
        self.mouse: QPointF | None = None
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(REST_MS)
        self.rest.timeout.connect(self.listen)
        QGuiApplication.instance().focusWindowChanged.connect(self.listen)

    def its_own(self) -> bool:
        """Whether the window in front is this one, or a dialog of it."""
        front = QApplication.activeWindow()
        while front is not None and front is not self.parent():
            front = front.parentWidget()
        return front is not None

    def listen(self, *_: object) -> None:
        if self.rest.isActive() and not self.close_look:
            return
        found = QGuiApplication.focusWindow()
        if found is not None and found not in self.windows and self.its_own():
            self.deaf()
            found.installEventFilter(self)
            self.windows.append(found)

    def deaf(self) -> None:
        for window in self.windows:
            try:
                window.removeEventFilter(self)
            except RuntimeError:
                pass  # a dialog's, closed since
        self.windows.clear()

    def look_closely(self, on: bool) -> None:
        """While something waits for a quiet moment: every key and click counts, and pressed says when the last was."""
        if on and not self.close_look:
            self.pressed = time.monotonic()
        self.close_look = on
        self.listen()

    def eventFilter(self, _watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if kind in PRESSES:
            self.pressed = time.monotonic()
        elif kind == QEvent.Type.MouseMove:
            at, before = event.globalPosition(), self.mouse
            self.mouse = at
            if before is None or (at - before).manhattanLength() < FAR:
                return False
        else:
            return False
        if not self.rest.isActive():
            self.rest.start()
            self.mouse = None
            self.touched.emit()
            if not self.close_look:
                QTimer.singleShot(0, self.hush)  # not from inside its own filter
        return False

    def hush(self) -> None:
        if self.rest.isActive() and not self.close_look:
            self.deaf()
