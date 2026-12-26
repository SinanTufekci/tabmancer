"""Closing the window with handovers queued in it (h on sessions at work, handed over once they finish): they are this
window's, and nothing hands them over once it is closed, so it asks first (CloseDialog, in the small windows' frame). A
handover already being written is not asked about: the window waits for it (MainWindow.closeEvent)."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QAbstractItemView, QWidget

from . import look, panelparts
from .faces import STATES
from .house import Card, Cell, Col, Face, House, Line, Rows

SAYS = {"needs": "needs your OK", "asks": "asks you", "waiting": "waits for you", "stopped": "stopped", "idle": "idle"}
WHY = "Closed now, nothing hands them over. The sessions themselves go on."
WHY_ONE = "Closed now, nothing hands it over. The session itself goes on."


def waits(key: str, name: str, title: str = "", face: panelparts.Face | None = None) -> Line:
    """One whose handover waits here: who it is, what it is about and how it stands (its face as Space has it)."""
    state = face.state if face is not None else ""
    word = Cell(SAYS.get(state, "working"), STATES.get(state, look.QUIET)) if state else ""
    return Line(key, (Cell(name, bold=True), title, word),
                face=Face(face.cli, face.tint, face.state, face.lead, face.key) if face is not None else None)


class CloseDialog(House):
    """The sessions whose handovers wait here. Keep it open (Enter, Esc, or a click) rejects; Close anyway accepts, for
    the window to close after all: no key does that. Window-modal and never waited on (open(), not exec())."""

    def __init__(self, parent: QWidget, waiting: Iterable[Line], accent: str) -> None:
        lines = list(waiting)
        many = len(lines) != 1
        super().__init__(parent, "Close tabmancer?", f"{len(lines)} handover{'s wait' if many else ' waits'} here",
                         bit="worried", wide=660, accent=accent)
        held = self.add(Card("They wait for" if many else "It waits for", "each is handed over as soon as it finishes" if many else "handed over as soon as it finishes"))
        self.rows = held.add(Rows((Col(wide=170), Col(), Col(wide=100, right=True)), accent))
        self.rows.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # to read: nothing in it is picked
        self.rows.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.rows.fill(lines)
        self.tell(WHY if many else WHY_ONE, look.AMBER, "")
        self.leave = self.act("Close anyway", kind="danger", do=self.accept)
        self.keep = self.act("Keep it open", "Enter", "start", do=self.reject)
        self.finished.connect(self.deleteLater)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.reject()  # the safe one: the window and its handovers stay as they are
        else:
            super().keyPressEvent(event)
