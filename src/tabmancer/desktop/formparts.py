"""The window's dialogs' parts: one of a few words picked as pills (Choice, as the terminal's dialogs.Choice
picks), a card with a title over what it holds, and the line of keys at a dialog's foot."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import picks
from . import look

GAP = "   "  # between a key line's keys


def screen_room(widget: QWidget) -> QSize:
    """How large a window may be on widget's screen: the taskbar and the window's own title bar and edges left out."""
    return widget.screen().availableGeometry().size() - QSize(16, 40)


def _scrolls(area: QScrollArea, widget: QWidget, box: str = "background:transparent; border:none;") -> None:
    area.setWidget(widget)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setStyleSheet(
        f"QScrollArea {{ {box} }}"
        "QScrollArea > QWidget > QWidget { background:transparent; }"
        "QScrollBar:vertical { background:transparent; width:6px; margin:2px 0; }"
        "QScrollBar:horizontal { background:transparent; height:6px; margin:0 2px; }"
        f"QScrollBar::handle {{ background:{look.LINE}; border-radius:3px; min-height:24px; min-width:24px; }}"
        f"QScrollBar::handle:hover {{ background:{look.MUTED}; }}"
        "QScrollBar::add-line, QScrollBar::sub-line { height:0; width:0; }"
        "QScrollBar::add-page, QScrollBar::sub-page { background:none; }"
    )


def scroll_area(widget: QWidget, min_height: int = 92) -> QScrollArea:
    """widget in a frameless area that scrolls down, so that lists stay readable and nothing is cut."""
    area = QScrollArea()
    _scrolls(area, widget)
    area.setMinimumHeight(min_height)
    return area


class Listed(QScrollArea):
    """A dialog's rows: as high as they ask, or as its screen has room for (FitHeight gives it), then they scroll."""

    LEAST = 96  # about three rows
    EDGES = 2

    def __init__(self, rows: QWidget, box: str) -> None:
        super().__init__()
        _scrolls(self, rows, box)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys are the dialog's
        self.give(self.asks())

    def asks(self) -> int:
        return self.widget().sizeHint().height() + self.EDGES

    def give(self, height: int) -> None:
        asks = self.asks()
        self.setFixedHeight(max(min(asks, self.LEAST), min(asks, height)))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()  # a row more or less: the dialog weighs its height again
        return super().eventFilter(watched, event)


class FitHeight(QObject):
    """Keeps a dialog as high as its words ask at its width: a window's own minimum counts its wrapped words at
    their narrowest, so at its smallest (and at 200%, where it opened at it) its rows were cut at their foot.
    Never higher than its screen: listed gives way, and scrolls."""

    FITS = (QEvent.Type.Show, QEvent.Type.Resize, QEvent.Type.LayoutRequest)

    def __init__(self, dialog: QDialog, listed: Listed | None = None) -> None:
        super().__init__(dialog)
        self.listed = listed

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in self.FITS and isinstance(watched, QDialog) and watched.layout() is not None:
            layout = watched.layout()
            if layout.hasHeightForWidth() or self.listed is not None:
                asks = (layout.totalHeightForWidth(max(watched.width(), watched.minimumWidth()))
                        if layout.hasHeightForWidth() else layout.totalSizeHint().height())
                if self.listed is not None:
                    rest, most = asks - self.listed.height(), screen_room(watched).height()
                    self.listed.give(most - rest)
                    asks = rest + self.listed.minimumHeight()
                    if watched.height() > most:
                        watched.resize(watched.width(), asks)
                watched.setMinimumHeight(asks)
        return False


def fit_height(dialog: QDialog, listed: Listed | None = None) -> None:
    """dialog kept as high as its words ask at its width, whatever they come to (FitHeight); listed: its rows, which
    scroll where the screen has no room for them all."""
    keeper = FitHeight(dialog, listed)
    dialog.installEventFilter(keeper)


def keys_html(keys: Iterable[tuple[str, str]]) -> str:
    """'Enter hand over   Esc cancel': each key bold in mono, what it does muted in the label's font; the gaps
    kept (HTML folds spaces)."""
    return look.span(GAP).join(look.span(key, f"bold {look.TEXT}", mono=True) + look.span(f" {words}", look.MUTED)
                               for key, words in keys)


class Choice(QWidget):
    """One of a few words side by side, the one picked marked (● 300k  ○ 400k), as the terminal's Choice
    shows them. ←/→ (or Space) moves the mark while it has the focus, round from the last to the first;
    a click picks a word. labels: how a word is shown, where it is not shown as it is. A value not among
    the words (a 500k cap from config.json) is offered too, first, and stays picked (picks.choices): one
    swapped for the first word would be saved so. No value: the first word."""

    changed = Signal(str)

    def __init__(self, words: Iterable[str], value: str, accent: str, labels: dict[str, str] | None = None) -> None:
        super().__init__()
        self.words = picks.choices(words, value)
        self.labels = labels or {}
        self.accent = accent
        self.value = value if value in self.words else self.words[0]
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.idClicked.connect(self.picked)
        self._build_buttons()
        self.draw()

    def _build_buttons(self) -> None:
        for btn in list(self.group.buttons()):
            self.group.removeButton(btn)
            btn.deleteLater()
        while self._row.count():
            self._row.takeAt(0)
        for index in range(len(self.words)):
            pill = QPushButton()
            pill.setFont(look.font(9))
            pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the Choice has the focus, its words the mark
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(pill, index)
            self._row.addWidget(pill)
        self._row.addStretch(1)

    def set_options(self, words: Iterable[str], value: str, labels: dict[str, str] | None = None) -> None:
        """Replace the choice's words, labels, and active value in place without emitting `changed`."""
        new_words = picks.choices(words, value)
        new_labels = dict(labels or {})
        new_value = value if value in new_words else new_words[0]
        if new_words == self.words and new_labels == self.labels and new_value == self.value:
            return
        rebuild = new_words != self.words
        self.words = new_words
        self.labels = new_labels
        self.value = new_value
        if rebuild:
            self._build_buttons()
        self.draw()

    def pick(self, value: str) -> None:
        if value in self.words and value != self.value:
            self.value = value
            self.draw()
            self.changed.emit(value)

    def picked(self, index: int) -> None:
        self.setFocus()
        self.pick(self.words[index])

    def step(self, by: int) -> None:
        self.pick(self.words[(self.words.index(self.value) + by) % len(self.words)])

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Left:
            self.step(-1)
        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Space):
            self.step(1)
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.draw()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.draw()

    def shown(self, word: str) -> str:
        return f"{'●' if word == self.value else '○'} {self.labels.get(word, word)}"

    def draw(self) -> None:
        """The picked word lit, edged in the accent while the Choice has the focus."""
        for index, word in enumerate(self.words):
            pill = self.group.button(index)
            pill.setText(self.shown(word))
            if word == self.value:  # lifted; edged in the accent while focused, subtle hairline otherwise
                edge = self.accent if self.hasFocus() else look.EDGE_STRONG
                pill.setStyleSheet(f"color:{look.TEXT}; background:{look.LIFTED}; border:1px solid {edge};"
                                   f"border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; font-weight:600;")
            else:
                pill.setStyleSheet(f"color:{look.MUTED}; background:{look.RAISED}; border:1px solid {look.LINE};"
                                   f"border-radius:{look.RADIUS_SMALL}px; padding:3px 10px;")


class Card(QFrame):
    """A titled box: its title (and a muted word on what it shows) over what it holds (add)."""

    def __init__(self, title: str, about: str = "") -> None:
        super().__init__()
        self.setObjectName("card")
        self.setStyleSheet(look.card_qss())
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(10, 8, 10, 10)
        self.box.setSpacing(6)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.RichText)
        self.title.setFont(look.ui_font(9.5))
        self.title.setStyleSheet("background:transparent; border:none;")
        self.box.addWidget(self.title)
        self.set_title(title, about)

    def set_title(self, title: str, about: str = "") -> None:
        self.title.setText(look.span(title, f"bold {look.TEXT}") + (look.span(f"  {about}", look.MUTED) if about else ""))

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.box.addWidget(widget, stretch)
        return widget
