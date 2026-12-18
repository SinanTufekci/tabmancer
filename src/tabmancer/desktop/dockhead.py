"""A panel's head (look 2): a 52 px strip on the card, the title and a count at the left, float and close at the
right, and the room between them Bit's to stand in.

Bit's room is said on the panel itself, in its own coordinates: the properties bitLeft (past the words) and bitRight
(before the first button), written again whenever they move (marked then fires). Its floor is the top of the
panel's widget, right under the head.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QDockWidget, QHBoxLayout, QLabel, QToolButton, QWidget

from . import look

HEIGHT = 52  # a panel's head: room for Bit to stand in (Sinan's pick)
ROOM = 8  # between Bit's room and the words or the buttons on either side of it
BUTTON, ICON = 24, 16
GAP, WORDS_GAP, BUTTONS_GAP = 10, 8, 4  # before Bit's room; title to count; float to close: tight, so Bit
# has 44 px to stand in on a narrow panel's head too (the Projects panel at its first width)
TITLE_SIZE, COUNT_SIZE = 9.7, 8.5


def head_icon(kind: str, colour: str) -> QIcon:
    """A head button's icon drawn: close a cross, float a panel lifted off another; crisp at 100% and 200%."""
    made = QIcon()
    for ratio in (1, 2):
        pixmap = QPixmap(ICON * ratio, ICON * ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        pixmap.setDevicePixelRatio(ratio)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if kind == "close":
            p.setPen(QPen(QColor(colour), 1.4))
            p.drawLine(QPointF(4.5, 4.5), QPointF(11.5, 11.5))
            p.drawLine(QPointF(4.5, 11.5), QPointF(11.5, 4.5))
        elif kind == "fold":
            p.setPen(QPen(QColor(colour), 1.4))
            p.drawLine(QPointF(4.5, 6.2), QPointF(8.0, 10.0))
            p.drawLine(QPointF(8.0, 10.0), QPointF(11.5, 6.2))
        elif kind == "unfold":
            p.setPen(QPen(QColor(colour), 1.4))
            p.drawLine(QPointF(6.2, 4.5), QPointF(10.0, 8.0))
            p.drawLine(QPointF(10.0, 8.0), QPointF(6.2, 11.5))
        else:
            p.setPen(QPen(QColor(colour), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(6, 3, 7, 7), 1.5, 1.5)
            p.setBrush(QColor(look.CARD))
            p.drawRoundedRect(QRectF(3, 6, 7, 7), 1.5, 1.5)
        p.end()
        made.addPixmap(pixmap)
    return made


class DockHead(QWidget):
    """A panel's title bar widget. The clicks it does not take go on to the panel (dragged off, a double click
    floats it), as Qt asks of a title bar widget; its buttons take their own."""

    marked = Signal()  # bitLeft and bitRight written again

    def __init__(self, dock: QDockWidget) -> None:
        super().__init__(dock)
        self.dock = dock
        self.setObjectName("dockhead")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(
            f"QWidget#dockhead {{ background: {look.CARD}; border: 1px solid {look.LINE};"
            f" border-bottom: 1px solid {look.SUBLINE}; border-top-left-radius: {look.RADIUS}px;"
            f" border-top-right-radius: {look.RADIUS}px; }}"
            " QToolButton { background: transparent; border: none;"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
            f" QToolButton:hover {{ background: {look.RAISED}; }}"
        )
        self.setFixedHeight(HEIGHT)
        row = QHBoxLayout(self)
        self.row = row
        self.extras: list[QToolButton] = []  # a panel's own buttons, in words, left of float (add_button)
        row.setContentsMargins(16, 14, 8, 4)
        row.setSpacing(0)
        self.title = QLabel(dock.windowTitle())
        self.title.setFont(look.ui_font(TITLE_SIZE, bold=True))
        self.title.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
        self.count = QLabel()
        self.count.setFont(look.font(COUNT_SIZE))
        self.count.setStyleSheet(f"color: {look.QUIET}; background: transparent;")
        self.count.hide()
        self.floater = self.button("float", "Float the panel", lambda: dock.setFloating(not dock.isFloating()))
        self.closer = self.button("close", "Close the panel", dock.close)
        row.addWidget(self.title)
        row.addSpacing(WORDS_GAP)
        row.addWidget(self.count)
        row.addSpacing(GAP)
        row.addStretch(1)
        row.addWidget(self.floater)
        row.addSpacing(BUTTONS_GAP)
        row.addWidget(self.closer)
        dock.windowTitleChanged.connect(self.retitle)
        dock.featuresChanged.connect(self.follow_features)
        self.follow_features()

    def sizeHint(self) -> QSize:
        """52 px tall: the panel lays its head out by this, not by the fixed height (else the card would start
        under the words, 10 px into the head)."""
        return QSize(super().sizeHint().width(), HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(super().minimumSizeHint().width(), HEIGHT)

    def button(self, kind: str, tip: str, slot) -> QToolButton:
        made = QToolButton()
        made.setObjectName(f"dockhead-{kind}")
        made.setIcon(head_icon(kind, look.QUIET))
        made.setIconSize(QSize(ICON, ICON))
        made.setFixedSize(BUTTON, BUTTON)
        made.setToolTip(tip)
        made.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        made.clicked.connect(slot)
        return made

    def add_fold(self, slot) -> QToolButton:
        """A collapse/expand chevron left of float, so Projects or Tokens can fold down to its header strip."""
        made = self.button("fold", "Collapse panel", slot)
        made.setObjectName("dockhead-fold")
        self.row.insertWidget(self.row.indexOf(self.floater), made)
        self.row.insertSpacing(self.row.indexOf(self.floater), BUTTONS_GAP)
        self.extras.append(made)
        self.mark()
        return made

    def set_folded(self, button: QToolButton, folded: bool) -> None:
        button.setIcon(head_icon("unfold" if folded else "fold", look.QUIET))
        button.setToolTip("Expand panel" if folded else "Collapse panel")

    def add_button(self, words: str, tip: str, slot) -> QToolButton:
        """A button of the panel's own, in words, left of float (the Teams panel's New team); Bit's room ends
        before it."""
        made = QToolButton()
        made.setObjectName("dockhead-extra")
        made.setText(words)
        made.setFont(look.ui_font(9))
        made.setStyleSheet(f"color: {look.QUIET}; padding: 2px 8px;")
        made.setToolTip(tip)
        made.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        made.clicked.connect(slot)
        at = self.row.indexOf(self.floater)
        self.row.insertWidget(at, made)
        self.row.insertSpacing(at + 1, BUTTONS_GAP)
        self.extras.append(made)
        self.settle()
        return made

    def retitle(self, title: str) -> None:
        self.title.setText(title)
        self.settle()

    def set_count(self, words: str) -> None:
        """The words beside the title ('7 open · 14'), none for empty."""
        if words == self.count.text() and self.count.isVisible() == bool(words):
            return
        self.count.setText(words)
        self.count.setVisible(bool(words))
        self.settle()

    def follow_features(self, *_) -> None:
        """Float and close shown as the panel allows them."""
        features = self.dock.features()
        self.floater.setVisible(bool(features & QDockWidget.DockWidgetFeature.DockWidgetFloatable))
        self.closer.setVisible(bool(features & QDockWidget.DockWidgetFeature.DockWidgetClosable))
        self.settle()

    def settle(self) -> None:
        self.layout().activate()
        self.mark()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.mark()

    def mark(self) -> None:
        """Bit's room on the panel, in its coordinates: past the words to before the first button shown."""
        words = self.count if self.count.isVisibleTo(self) else self.title
        shown = [made for made in (*self.extras, self.floater, self.closer) if made.isVisibleTo(self)]
        end = shown[0].geometry().left() if shown else self.width() - self.layout().contentsMargins().right()
        left = self.mapTo(self.dock, words.geometry().topRight()).x() + 1 + ROOM
        right = self.mapTo(self.dock, self.rect().topLeft()).x() + end - ROOM
        self.dock.setProperty("bitLeft", left)
        self.dock.setProperty("bitRight", right)
        self.marked.emit()

    def mousePressEvent(self, event) -> None:
        event.ignore()

    def mouseMoveEvent(self, event) -> None:
        event.ignore()

    def mouseReleaseEvent(self, event) -> None:
        event.ignore()

    def mouseDoubleClickEvent(self, event) -> None:
        event.ignore()
