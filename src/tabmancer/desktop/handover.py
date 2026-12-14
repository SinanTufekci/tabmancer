"""h in the window: how a session's handover is written, asked as the terminal dashboard's h dialog asks it
(handoverview), in the same words (handoverwords: the ways and what handing over does; sessionwords: how
full its context is). The dialog only asks: the answer goes to the window's engine (Engine.start_handover),
which hands it over now, or once it finishes when it is working."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import handoverwords, sessionwords
from ..sessions import Session, _shorten
from . import look

HINT = (("Enter", "hand over"), ("↑↓", "the other way"), ("Esc", "cancel"))
TITLE_CHARS = 50  # the session's title in the heading, clipped as the terminal's dialog clips it


def parts_html(parts: list[tuple[str, str]]) -> str:
    """(words, style) parts, as sessionwords gives them, as HTML for a QLabel."""
    return "".join(look.span(words, style, mono=look.an_email(words)) for words, style in parts)


def way_html(way: handoverwords.Way) -> str:
    return (look.span(way.title, f"bold {look.TEXT}") + look.span(f"  {way.why}", look.MUTED) + "<br>"
            + look.span(f"  {way.how}", look.MUTED))


def _divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{look.LINE}; border:none;")
    return line


def label(html: str, wrap: bool = False, mono: bool = False) -> QLabel:
    """A dialog's words in the window's font (look 2); mono for what lines up in columns (stats' tables)."""
    made = QLabel(html)
    made.setTextFormat(Qt.TextFormat.RichText)
    made.setFont(look.font(9.5) if mono else look.ui_font(9.5))
    made.setWordWrap(wrap)
    made.setStyleSheet("background:transparent;")
    return made


class HandoverDialog(QDialog):
    """Enter (or a double click) on a way closes it and calls then with the way's id ("self": the session
    writes it; "transcript": Claude writes it from the transcript); Esc closes it, then never called.
    Window-modal and never waited on (open(), not exec()): the window goes on reading meanwhile."""

    def __init__(self, parent: QWidget, session: Session, then: Callable[[str], None], accent: str) -> None:
        super().__init__(parent)
        self.then = then
        self.answered = False
        self.setWindowTitle(f"Hand over · {session.project}")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(640)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        box.addWidget(label(look.span("Hand over  ", f"bold {look.TEXT}") + look.span(session.project, f"bold {look.CYAN}")
                            + look.span(f"  “{_shorten(session.title, TITLE_CHARS)}”", look.TEXT)))
        box.addWidget(label(look.span("Context ", look.MUTED) + parts_html(sessionwords.fill_parts(session))))
        self.about = label(look.span(handoverwords.about(session), look.MUTED), wrap=True)
        box.addWidget(self.about)
        self.ways = QListWidget()
        self.ways.setFont(look.ui_font(9.5))
        for way in handoverwords.ways(session):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, way.id)
            shown = label(way_html(way))
            shown.setContentsMargins(6, 5, 6, 5)
            item.setSizeHint(shown.sizeHint())
            self.ways.addItem(item)
            self.ways.setItemWidget(item, shown)
        self.ways.setCurrentRow(0)
        self.ways.setFixedHeight(sum(self.ways.sizeHintForRow(row) for row in range(self.ways.count())) + 10)
        self.ways.itemActivated.connect(self.choose)  # Enter, or a double click
        box.addWidget(self.ways)
        box.addWidget(_divider())
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 4, 0, 0)
        foot.setSpacing(8)
        foot.addWidget(label(look.span("   ").join(look.span(key, f"bold {look.TEXT}", mono=True)
                                                    + look.span(f" {words}", look.MUTED)
                                                    for key, words in HINT)))  # the gaps kept: HTML folds spaces
        foot.addStretch(1)
        self.cancel_btn = self._button("Cancel", accent, primary=False)
        self.cancel_btn.clicked.connect(self.reject)
        self.confirm_btn = self._button("Hand over  Enter", accent, primary=True)
        self.confirm_btn.clicked.connect(self.choose_current)
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.confirm_btn)
        box.addLayout(foot)
        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; }}"
            f"QListWidget {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS}px; outline:none; padding:2px; }}"
            f"QListWidget::item {{ border-radius:{look.RADIUS_SMALL}px; }}"
            f"QListWidget::item:hover {{ background:{look.HOVER}; }}"
            f"QListWidget::item:selected {{ background:{look.RAISED}; border-left:2px solid {accent}; }}"
        )
        self.finished.connect(self.deleteLater)

    def _button(self, text: str, accent: str, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setFont(look.ui_font(9, bold=primary))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            btn.setStyleSheet(
                f"QPushButton {{ color:{look.GROUND}; background:{accent}; border:1px solid {accent};"
                f" border-radius:{look.RADIUS_SMALL}px; padding:5px 14px; font-weight:600; }}"
                f"QPushButton:hover {{ background:{look.TEXT}; border-color:{look.TEXT}; }}"
            )
        else:
            btn.setStyleSheet(
                f"QPushButton {{ color:{look.TEXT}; background:{look.RAISED}; border:1px solid {look.LINE};"
                f" border-radius:{look.RADIUS_SMALL}px; padding:5px 12px; }}"
                f"QPushButton:hover {{ background:{look.LIFTED}; border-color:{look.MUTED}; }}"
            )
        return btn

    def choose_current(self) -> None:
        """Confirm the currently highlighted way (for the clickable Hand over button)."""
        item = self.ways.currentItem()
        if item is not None:
            self.choose(item)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.ways.setFocus()  # ↑↓ and Enter go to the ways at once

    def ids(self) -> list[str]:
        return [self.ways.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self.ways.count())]

    def choose(self, item: QListWidgetItem) -> None:
        """A way picked: the dialog closes, then the answer goes on (once, however it was picked)."""
        if self.answered:
            return
        self.answered = True
        how = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        self.then(how)
