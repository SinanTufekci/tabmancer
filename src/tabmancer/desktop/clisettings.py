""", in the window: which CLIs' sessions the window lists, and which of them is the main one, as the terminal
dashboard's , dialog picks them (CliSettingsDialog: a heading, a row for each CLI, the main CLI and the
keys). What it says and what its keys do are clis.py's (Picked, Saved and the dialog's words): one copy with
the terminal's. Nothing is saved till Enter.
"""

from __future__ import annotations

from PySide6.QtCore import QMargins, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import clis
from . import look
from .formparts import fit_height, keys_html
from .handover import label

TITLE = "CLI settings"  # the dialog's window title


def parts_html(parts: list[clis.Part]) -> str:
    """clis' (words, style) parts as HTML for a QLabel, a line break kept; an email in mono (an id)."""
    return "".join(look.styled(words, style, mono=look.an_email(words)) for words, style in parts)


ROOM = QMargins(10, 5, 10, 5)  # round a row's words: its own margins, counted in its size (a style
# sheet's padding is not, at 200% it cut a row's foot)
BOX, NAME = 30, 128  # a row's columns: its [x] (mono), the CLI's name; installed after them, what it reads under


def option_html(parts: list[clis.Part]) -> str:
    """A CLI's row (clis.option_parts) laid out in columns, as the terminal's padding lines them up in its cells:
    [x] in mono, the name, installed; what it reads on a line of its own under the name."""
    (box, box_style), (name, name_style), (found, found_style), (reads, reads_style) = parts
    cell = '<td style="padding:0;" width="{}">{}</td>'
    top = (cell.format(BOX, look.styled(box.strip(), box_style, mono=True))
           + cell.format(NAME, look.styled(name.strip(), name_style)) + cell.format("", look.styled(found, found_style)))
    under = cell.format(BOX, "") + f'<td colspan="2" style="padding:0;">{look.styled(reads.strip(), reads_style)}</td>'
    return f'<table width="100%" cellspacing="0" cellpadding="0"><tr>{top}</tr><tr>{under}</tr></table>'


class Row(QLabel):
    """A CLI's row: a click turns it on or off (clicked: its place in the list)."""

    clicked = Signal(int)

    def __init__(self, at: int) -> None:
        super().__init__()
        self.at = at
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(look.ui_font(9.5))
        self.setContentsMargins(ROOM)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.at)
            event.accept()
        else:
            super().mousePressEvent(event)


class PickRow(Row):
    """A row in a list to pick from: a click picks it, a double click chooses it (chosen: its place in the list)."""

    chosen = Signal(int)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.at)
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class CliSettingsDialog(QDialog):
    """↑↓ pick a CLI, Space (or a click) turns it on or off, m picks the main CLI, Enter saves (saved, and it
    closes), Esc leaves things as they were. Window-modal, never waited on."""

    saved = Signal(object)  # what Enter came to (clis.Saved)

    def __init__(self, parent: QWidget, accent: str) -> None:
        super().__init__(parent)
        self.picked = clis.Picked.saved()
        self.names = list(clis.CLIS)
        self.at = 0
        self.accent = accent
        self.answered = False
        self.setWindowTitle(TITLE)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(680)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the keys are the dialog's: nothing in it takes the focus
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        box.addWidget(label(look.span(clis.SETTINGS_TITLE, f"bold {look.TEXT}")))
        box.addWidget(label(look.span(clis.SETTINGS_ABOUT, look.MUTED), wrap=True))
        listed = QFrame()
        listed.setObjectName("listed")
        rows = QVBoxLayout(listed)
        rows.setContentsMargins(0, 4, 0, 4)
        rows.setSpacing(2)
        self.rows: list[Row] = []
        for at in range(len(self.names)):
            row = Row(at)
            row.setWordWrap(True)  # its columns (option_html) laid out at its width, its height to fit them
            row.clicked.connect(self.click)
            rows.addWidget(row)
            self.rows.append(row)
        box.addWidget(listed)
        self.main = label("", wrap=True)
        box.addWidget(self.main)
        self.agy_exp = QCheckBox("Experimental Antigravity live telemetry (SQLite/protobuf probes — off by default)")
        self.agy_exp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.agy_exp.setFont(look.ui_font(9.0))
        self.agy_exp.setStyleSheet(f"QCheckBox {{ color:{look.MUTED}; padding:2px 0; }}")
        self.agy_exp.setToolTip(
            "Reads Antigravity's undocumented internal SQLite WAL/SHM and protobuf step metadata "
            "for live tool labels and individual model quota resets. May break across agy updates."
        )
        self._agy_exp_initial = clis.agy_experimental()
        self.agy_exp.setChecked(self._agy_exp_initial)
        box.addWidget(self.agy_exp)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 2, 0, 0)
        btn_row.setSpacing(6)
        r = look.RADIUS_SMALL
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("clisettings-cancel-btn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_btn.setFont(look.ui_font(8.8))
        self.cancel_btn.setStyleSheet(
            f"QPushButton {{ background: {look.RAISED}; color: {look.QUIET}; border: 1px solid {look.LINE};"
            f" border-radius: {r}px; padding: 4px 10px; }}"
            f"QPushButton:hover {{ background: {look.LIFTED}; color: {look.TEXT}; border-color: #3a3a44; }}"
        )
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("clisettings-save-btn")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.save_btn.setFont(look.ui_font(8.8, bold=True))
        self.save_btn.setStyleSheet(
            f"QPushButton {{ background: {look.LIFTED}; color: {look.TEXT}; border: 1px solid {accent};"
            f" border-radius: {r}px; padding: 4px 12px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: #32323c; }}"
        )
        self.save_btn.clicked.connect(self.save)
        btn_row.addStretch(1)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        box.addLayout(btn_row)

        self.keys = label(keys_html(clis.SETTINGS_KEYS))
        box.addWidget(self.keys)
        self.setStyleSheet(f"QDialog {{ background:{look.GROUND}; }}"
                           f"QFrame#listed {{ background:{look.BLACK}; border:none; }}")
        self.finished.connect(self.deleteLater)
        fit_height(self)  # at 680 px (200%) its rows' second lines were cut off
        self.draw()

    def draw(self) -> None:
        """Each CLI's row as the terminal's dialog words it, the picked one lit; the main CLI below."""
        for at, (name, row) in enumerate(zip(self.names, self.rows, strict=True)):
            row.setText(option_html(clis.option_parts(name, name in self.picked.on)))
            edge, ground = (self.accent, look.PANEL) if at == self.at else ("transparent", "transparent")
            row.setStyleSheet(f"background:{ground}; border-left:2px solid {edge};")
        self.main.setText(parts_html(clis.main_parts(self.picked.main)))
        self.agy_exp.setVisible("agy" in self.picked.on)

    def click(self, at: int) -> None:
        self.at = at
        self.toggle()

    def toggle(self) -> None:
        self.picked.toggle(self.names[self.at])
        self.draw()

    def step(self, by: int) -> None:
        self.at = (self.at + by) % len(self.names)
        self.draw()

    def turn_main(self) -> None:
        self.picked.turn_main()
        self.draw()

    def save(self) -> None:
        if self.answered:
            return
        self.answered = True
        saved = self.picked.save()
        if self.agy_exp.isChecked() != self._agy_exp_initial:
            clis.set_agy_experimental(self.agy_exp.isChecked())
        self.accept()
        self.saved.emit(saved)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Up:
            self.step(-1)
        elif key == Qt.Key.Key_Down:
            self.step(1)
        elif key == Qt.Key.Key_Space:
            self.toggle()
        elif key == Qt.Key.Key_M and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            self.turn_main()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.save()
        else:
            super().keyPressEvent(event)  # Esc: rejected, nothing saved
