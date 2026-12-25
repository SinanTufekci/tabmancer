"""How a side panel of Space comes and goes: it glides in from the window's edge at its side and out to it again.

A step only moves the panel: its size is the one it will have, so nothing in it is laid out again, and what is
seen is the panel itself, so a click on the way hits what is under it. Nothing runs while a panel stands, and
with less motion than full it is there, or gone, at once."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QObject, QRect, QVariantAnimation
from PySide6.QtWidgets import QWidget

IN_MS, OUT_MS = 190, 150
AIR = 12  # the clear pixels between a panel and the window's edge


class Slide(QObject):
    """One panel's. side: 1 at the window's right edge, -1 at its left."""

    def __init__(self, panel: QWidget, side: int) -> None:
        super().__init__(panel)
        self.panel, self.side = panel, side
        self.motion = "off"  # teamgraph.motion()'s words; the window tells it
        self.at = panel.geometry()  # where it stands once it has come
        self.off = 0.0  # how far from there it is now, towards its edge
        self.leaving = False
        self.run = QVariantAnimation(self)
        self.run.valueChanged.connect(self.step)
        self.run.finished.connect(self.done)

    @property
    def moving(self) -> bool:
        return self.run.state() == QVariantAnimation.State.Running

    def put(self, rect: QRect) -> bool:
        """Where it stands now: at once, or while it comes, that much further on. Whether that changed."""
        changed = rect != self.at or self.panel.size() != rect.size()
        self.at = QRect(rect)
        self.panel.setGeometry(rect.translated(self.side * round(self.off), 0))
        return changed

    def come(self, off: int | None = None) -> None:
        """Shown, gliding in from the edge, from where it is when it was on its way out; off: from only so far."""
        was_out = self.panel.isHidden()
        if not (was_out or self.leaving or off):
            return  # it stands there, or is on its way
        self.leaving = False
        if not self.lively():
            self.settle()
            self.panel.show()
            return
        if was_out or off is not None:
            self.off = float(self.whole() if off is None else off)
        self.panel.move(self.at.x() + self.side * round(self.off), self.at.y())
        self.panel.show()
        self.go_to(0.0, IN_MS, QEasingCurve.Type.OutCubic)

    def leave(self) -> None:
        """Out to the edge, then hidden."""
        if self.panel.isHidden() or self.leaving:
            return
        if not self.lively():
            self.settle()
            self.panel.hide()
            return
        self.leaving = True
        self.go_to(float(self.whole()), OUT_MS, QEasingCurve.Type.InCubic)

    def settle(self) -> None:
        """Where it was going, now."""
        self.run.stop()
        self.off = 0.0
        if self.leaving:
            self.leaving = False
            self.panel.hide()
        self.panel.setGeometry(self.at)

    def whole(self) -> int:
        return self.at.width() + AIR

    def lively(self) -> bool:
        host = self.panel.parentWidget()
        return self.motion == "full" and host is not None and host.isVisible()

    def go_to(self, off: float, ms: int, curve: QEasingCurve.Type) -> None:
        self.run.stop()
        self.run.setStartValue(float(self.off))
        self.run.setEndValue(float(off))
        self.run.setDuration(ms)
        self.run.setEasingCurve(curve)
        self.run.start()

    def step(self, off: float) -> None:
        self.off = float(off)
        self.panel.move(self.at.x() + self.side * round(self.off), self.at.y())

    def done(self) -> None:
        self.settle()
